"""Phase 2 backfill: process all historical GCS prefixes chronologically.

Two-phase design (SCD2 state is order-dependent, Bronze appends are not):

  Phase A — Bronze, parallel:
      python backfill.py --bronze-only [--workers 4]
      Loads each date's Bronze partition. Order-independent, so dates run in a
      thread pool. Failures are collected and reported; the phase always runs
      to completion (a failed date can simply be retried — shard loading is
      idempotent).

  Phase B — Gold, strictly serial:
      python backfill.py --gold-only
      Materializes Silver and applies SCD2 + facts for each date IN ORDER.
      Halts on the first date that still fails after 3 attempts (continuing
      past a gap would corrupt SCD2 history); pass --continue-on-error to
      override.

Running with no phase flag does the full pipeline serially per date (slower,
but fine for short ranges).

Usage:
    python backfill.py                          # Jan 1 2026 → yesterday, full pipeline
    python backfill.py 2026-03-01 2026-06-24    # custom date range
    python backfill.py --dry-run                # list prefixes without loading
    python backfill.py --bronze-only --workers 6
    python backfill.py --gold-only
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

from ingest import resolve_prefix_for_date
from main import run_pipeline

DEFAULT_START = date(2026, 1, 1)
MAX_ATTEMPTS = 3


def _attempt_date(current: date, bronze_only: bool, gold_only: bool) -> bool:
    """Run one date with retries. Returns True on success."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            run_pipeline(
                target_date=current,
                bronze_only=bronze_only,
                gold_only=gold_only,
                allow_backfill=True,
            )
            return True
        except Exception as exc:
            print(f"  ✗ {current}: attempt {attempt}/{MAX_ATTEMPTS} failed: {exc}")
    return False


def run_backfill(
    start_date: date,
    end_date: date,
    dry_run: bool = False,
    bronze_only: bool = False,
    gold_only: bool = False,
    continue_on_error: bool = False,
    workers: int = 4,
) -> None:
    """Process each date in [start_date, end_date] chronologically."""
    mode = "BRONZE-ONLY" if bronze_only else "GOLD-ONLY" if gold_only else "FULL"
    print(f"Backfill: {start_date} → {end_date} ({'DRY RUN' if dry_run else mode})")

    # Discover which dates actually have data
    dates: list[date] = []
    missing = 0
    current = start_date
    while current <= end_date:
        prefix = resolve_prefix_for_date(current)
        if prefix is not None:
            dates.append(current)
            if dry_run:
                print(f"  [{len(dates)}] {prefix}  (data_date={current - timedelta(days=3)})")
        else:
            missing += 1
            print(f"  — {current}: no data in GCS (skipping)")
        current += timedelta(days=1)

    if dry_run:
        print(f"\nDry run complete: {len(dates)} dates available, {missing} without GCS data")
        return

    failed: list[date] = []

    if bronze_only and workers > 1:
        # Phase A: order-independent — run dates in parallel
        print(f"\nLoading Bronze for {len(dates)} dates with {workers} workers...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_attempt_date, d, True, False): d for d in dates
            }
            for future in as_completed(futures):
                if not future.result():
                    failed.append(futures[future])
    else:
        # Full pipeline or Phase B: strictly serial, chronological
        for d in dates:
            print(f"\n{'=' * 60}\nProcessing {d}\n{'=' * 60}")
            if _attempt_date(d, bronze_only, gold_only):
                continue
            failed.append(d)
            if not continue_on_error:
                print(
                    f"\nHALTED at {d} after {MAX_ATTEMPTS} attempts. "
                    f"Completed through {d - timedelta(days=1)}. "
                    f"Fix the issue and re-run with start date {d} "
                    f"(SCD2 requires dates to be applied in order — do not skip)."
                )
                sys.exit(1)

    print(f"\nBackfill complete: {len(dates) - len(failed)} dates processed, "
          f"{len(failed)} failed, {missing} skipped (no GCS data)")
    if failed:
        print("Failed dates: " + ", ".join(str(d) for d in sorted(failed)))
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("start", nargs="?", type=date.fromisoformat, default=DEFAULT_START)
    parser.add_argument("end", nargs="?", type=date.fromisoformat,
                        default=date.today() - timedelta(days=1))
    parser.add_argument("--dry-run", action="store_true", help="list prefixes without loading")
    parser.add_argument("--bronze-only", action="store_true",
                        help="Phase A: load Bronze partitions only (parallelizable)")
    parser.add_argument("--gold-only", action="store_true",
                        help="Phase B: Silver + Gold only, strictly serial")
    parser.add_argument("--continue-on-error", action="store_true",
                        help="do not halt the serial phase on a failed date (dangerous for SCD2)")
    parser.add_argument("--workers", type=int, default=4,
                        help="parallel workers for --bronze-only (default 4)")
    args = parser.parse_args()

    if args.bronze_only and args.gold_only:
        parser.error("--bronze-only and --gold-only are mutually exclusive")

    run_backfill(
        args.start, args.end,
        dry_run=args.dry_run,
        bronze_only=args.bronze_only,
        gold_only=args.gold_only,
        continue_on_error=args.continue_on_error,
        workers=args.workers,
    )
