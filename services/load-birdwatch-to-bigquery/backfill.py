"""Phase 2 backfill: process all historical GCS prefixes chronologically.

Iterates from START_DATE to END_DATE (inclusive), running the full pipeline
for each date that has data in the bucket.

Usage:
    python backfill.py                          # Jan 1 2026 → yesterday
    python backfill.py 2026-03-01 2026-06-24    # custom date range
    python backfill.py --dry-run                # list prefixes without loading
"""

import sys
from datetime import date, timedelta

from ingest import BUCKET_NAME, GCS_CLIENT, get_latest_prefix, prefix_from_date
from main import run_pipeline

DEFAULT_START = date(2026, 1, 1)


def prefix_exists(prefix: str) -> bool:
    """Return True if at least one blob with the given prefix exists in GCS."""
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    blobs = list(bucket.list_blobs(prefix=prefix, max_results=1))
    return len(blobs) > 0


def run_backfill(
    start_date: date,
    end_date: date,
    dry_run: bool = False,
) -> None:
    """Process each date in [start_date, end_date] chronologically."""
    print(f"Backfill: {start_date} → {end_date} ({'DRY RUN' if dry_run else 'LIVE'})")

    current = start_date
    found = 0
    missing = 0

    while current <= end_date:
        prefix = prefix_from_date(current)
        if prefix_exists(prefix):
            found += 1
            if dry_run:
                data_date = current - timedelta(days=3)
                print(f"  [{found}] {prefix}  (data_date={data_date})")
            else:
                print(f"\n{'='*60}")
                print(f"Processing {prefix}  ({current})")
                print(f"{'='*60}")
                try:
                    run_pipeline(target_date=current)
                except Exception as exc:
                    print(f"  ✗ FAILED for {prefix}: {exc}")
                    # Continue with next date rather than aborting the backfill
        else:
            missing += 1
            print(f"  — {prefix}: no data in GCS (skipping)")

        current += timedelta(days=1)

    print(f"\nBackfill complete: {found} dates processed, {missing} skipped (no GCS data)")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in sys.argv

    start = date.fromisoformat(args[0]) if len(args) > 0 else DEFAULT_START
    end = date.fromisoformat(args[1]) if len(args) > 1 else date.today() - timedelta(days=1)

    run_backfill(start, end, dry_run=dry_run)
