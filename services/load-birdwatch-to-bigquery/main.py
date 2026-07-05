"""Cloud Function entry point for the Birdwatch → BigQuery load pipeline.

Triggered via HTTP (same pattern as download-birdwatch-daily).
Accepts an optional 'date' parameter (YYYY-MM-DD) to process a specific day;
defaults to today's date (which resolves to the latest available GCS prefix).

Pipeline steps:
  1. Resolve GCS prefix for the target date
  2. Stream ZIPs from GCS, validate headers, concatenate shards
  3. Append raw data to Bronze (WRITE_APPEND, partitioned by _data_date)
  4. Silver is automatic (BigQuery views — no action)
  5. SCD2 MERGE → gold.dim_notes
  6. SCD2 MERGE → gold.dim_users
  7. INSERT new rows → gold.fact_ratings
  8. INSERT new rows → gold.fact_note_status_snapshots
  9. MERGE (upsert) → gold.fact_note_requests
  10. Write pipeline_log entry
"""

import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

import functions_framework
from google.cloud import bigquery

from bronze import CATEGORY_TO_TABLE, load_shard_to_bronze
from ingest import (
    CATEGORIES,
    data_date_from_prefix,
    get_latest_prefix,
    list_blobs_for_prefix,
    prefix_from_date,
    prepare_shard_for_bq_load,
)
from load_facts import (
    load_fact_note_requests,
    load_fact_note_status_snapshots,
    load_fact_ratings,
)
from scd2 import merge_dim_notes, merge_dim_users

PROJECT = "birdwatch2025"
BQ_CLIENT = bigquery.Client()

# 2 parallel ZIPs in memory: 2 × 1.5 GB ≈ 3 GB, safely within the 4 GiB container limit
_MAX_SHARD_WORKERS = 2


def _load_shard(blob_name: str, category: str, gcs_prefix: str, data_date: date, load_ts: str) -> int:
    """Thread-safe: download ZIP, re-gzip with metadata, load to Bronze, return row count."""
    gcs_uri, temp_blob_name = prepare_shard_for_bq_load(
        blob_name, category, gcs_prefix, data_date, load_ts
    )
    return load_shard_to_bronze(category, gcs_uri, temp_blob_name, data_date)


def _get_loaded_shards(table_id: str, data_date: date) -> set[str]:
    """Return the set of _source_filename values already in the Bronze partition for data_date.

    Used for idempotent restarts: if a shard is already loaded we skip it rather than
    WRITE_APPEND duplicates.  Queries are partition-pruned so cost is minimal.
    """
    rows = BQ_CLIENT.query(
        f"SELECT DISTINCT _source_filename FROM `{table_id}` WHERE _data_date = '{data_date}'"
    ).result()
    return {r[0] for r in rows if r[0]}


def log_pipeline_run(
    run_date: date,
    gcs_prefix: str,
    data_date: date,
    status: str,
    row_counts: dict,
    error_message: str | None,
    started_at: datetime,
) -> None:
    rows = [{
        "run_id": None,  # BigQuery will assign via ROW_NUMBER in a scheduled query; leave NULL here
        "run_date": run_date.isoformat(),
        "gcs_prefix": gcs_prefix,
        "data_date": data_date.isoformat(),
        "status": status,
        "notes_rows": row_counts.get("notes", 0),
        "ratings_rows": row_counts.get("ratings", 0),
        "status_history_rows": row_counts.get("noteStatusHistory", 0),
        "users_rows": row_counts.get("userEnrollment", 0),
        "requests_rows": row_counts.get("batSignals", 0),
        "error_message": error_message,
        "started_at": started_at.isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }]
    errors = BQ_CLIENT.insert_rows_json(f"{PROJECT}.gold.pipeline_log", rows)
    if errors:
        print(f"Warning: pipeline_log insert errors: {errors}")


def run_pipeline(target_date: date | None = None) -> dict:
    """Run the full Bronze → Gold pipeline for a given download date.

    Args:
        target_date: The download date used to derive the GCS prefix.
                     If None, resolves the latest available prefix automatically.
    """
    started_at = datetime.now(timezone.utc)
    run_date = date.today()
    row_counts: dict[str, int] = {}

    # Step 1: Resolve prefix
    if target_date is not None:
        gcs_prefix = prefix_from_date(target_date)
        data_date = target_date - timedelta(days=3)
    else:
        gcs_prefix = get_latest_prefix()
        data_date = data_date_from_prefix(gcs_prefix)

    print(f"Pipeline starting: prefix={gcs_prefix}  data_date={data_date}")
    try:
        # Step 2: Discover blobs
        blobs_by_category = list_blobs_for_prefix(gcs_prefix)
        print(f"Found blobs for prefix '{gcs_prefix}': {blobs_by_category}")
        missing = [cat for cat in CATEGORIES if cat not in blobs_by_category]
        if missing:
            raise RuntimeError(f"Missing categories in GCS prefix '{gcs_prefix}': {missing}")

        # Step 3: Bronze — unzip each shard to temp GCS, load via native BQ load job.
        # Shards within a category are processed _MAX_SHARD_WORKERS at a time to halve
        # elapsed time for large categories (ratings: 8 × 1.4 GB ZIPs).
        # Idempotency: shards already present in the Bronze partition are skipped so
        # a timed-out run can be safely resumed without truncating bronze.
        print("\n[Bronze]")
        load_ts = datetime.now(timezone.utc).isoformat()
        for category in CATEGORIES:
            blob_names = blobs_by_category[category]
            table_id = CATEGORY_TO_TABLE[category]
            print(f"  Loading {category} ({len(blob_names)} shard(s))...")
            print(f"  table_id: {table_id}")

            already_loaded = _get_loaded_shards(table_id, data_date)
            pending = [bn for bn in blob_names if bn not in already_loaded]
            if len(pending) < len(blob_names):
                print(f"    Skipping {len(blob_names) - len(pending)} shard(s) already in partition {data_date}")
            if not pending:
                row_counts[category] = 0
                continue

            category_rows = 0
            with ThreadPoolExecutor(max_workers=_MAX_SHARD_WORKERS) as pool:
                futures = {
                    pool.submit(_load_shard, bn, category, gcs_prefix, data_date, load_ts): bn
                    for bn in pending
                }
                for future in as_completed(futures):
                    category_rows += future.result()

            row_counts[category] = category_rows

        # Step 4: Silver is automatic (BigQuery views — no action needed)
        print("\n[Silver] Views auto-reflect new Bronze partition — no action needed.")

        # Step 5 & 6: SCD2 dims
        print("\n[Gold — Dimensions]")
        merge_dim_notes(reference_date=data_date)
        merge_dim_users(reference_date=data_date)

        # Steps 7–9: Facts
        print("\n[Gold — Facts]")
        load_fact_ratings(reference_date=data_date)
        load_fact_note_status_snapshots(reference_date=data_date)
        load_fact_note_requests()

        # Step 10: Log success
        log_pipeline_run(run_date, gcs_prefix, data_date, "SUCCESS", row_counts, None, started_at)
        print(f"\nPipeline complete ✓  prefix={gcs_prefix}  data_date={data_date}")

        return {
            "status": "SUCCESS",
            "gcs_prefix": gcs_prefix,
            "data_date": data_date.isoformat(),
            "row_counts": row_counts,
        }

    except Exception as exc:
        error_msg = traceback.format_exc()
        print(f"\nPipeline FAILED:\n{error_msg}")
        log_pipeline_run(run_date, gcs_prefix, data_date, "FAILED", row_counts, str(exc), started_at)
        raise


@functions_framework.http
def load_birdwatch_to_bigquery(request):
    """HTTP Cloud Function entry point."""
    request_json = request.get_json(silent=True)
    request_args = request.args

    target_date = None
    if request_json and "date" in request_json:
        target_date = datetime.strptime(request_json["date"], "%Y-%m-%d").date()
    elif request_args and "date" in request_args:
        target_date = datetime.strptime(request_args["date"], "%Y-%m-%d").date()

    result = run_pipeline(target_date=target_date)
    return result


if __name__ == "__main__":
    import sys
    td = datetime.strptime(sys.argv[1], "%Y-%m-%d").date() if len(sys.argv) > 1 else None
    run_pipeline(target_date=td)
