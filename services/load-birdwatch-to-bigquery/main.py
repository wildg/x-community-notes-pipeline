"""Cloud Function entry point for the Birdwatch → BigQuery load pipeline.

Triggered via HTTP (same pattern as download-birdwatch-daily).
Accepts an optional 'date' parameter (YYYY-MM-DD) to process a specific day;
defaults to today's date (which resolves to the latest available GCS prefix).
Optional boolean parameters: 'bronze_only', 'gold_only', 'allow_backfill'.

Pipeline steps:
  1. Resolve GCS prefix for the target date
  2. Freshness guard: refuse to load a data_date older than the last success
     (unless allow_backfill)
  3. Bronze: stream ZIPs from GCS, validate headers, append raw data
     (WRITE_APPEND, partitioned by _data_date; already-loaded shards skipped)
  4. Silver: materialize silver.wrk_* tables for this exact _data_date
  5. SCD2 (single transaction) → gold.dim_notes
  6. SCD2 (single transaction) → gold.dim_users
  7. INSERT new rows → gold.fact_ratings (watermark-filtered)
  8. INSERT new rows → gold.fact_note_status_snapshots
  9. MERGE (upsert) → gold.fact_note_requests
  10. Write pipeline_log entry (INSERT DML, not streaming)
"""

import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone

import functions_framework
from google.cloud import bigquery

from bronze import BUCKET_NAME, CATEGORY_TO_TABLE, GCS_CLIENT, load_shard_to_bronze
from ingest import (
    CATEGORIES,
    data_date_from_prefix,
    get_latest_prefix,
    list_blobs_for_prefix,
    prepare_shard_for_bq_load,
    resolve_prefix_for_date,
)
from load_facts import (
    load_fact_note_requests,
    load_fact_note_status_snapshots,
    load_fact_ratings,
)
from scd2 import merge_dim_notes, merge_dim_users
from silver import materialize_silver

PROJECT = "birdwatch2025"
BQ_CLIENT = bigquery.Client()

# Shards are streamed (never fully in memory), so this is bound by CPU/network,
# not RAM — see ingest.prepare_shard_for_bq_load.
_MAX_SHARD_WORKERS = 4


def _load_shard(blob_name: str, category: str, gcs_prefix: str, data_date: date, load_ts: str) -> int:
    """Thread-safe: stream ZIP → GZIP TSV in GCS, load to Bronze, return row count."""
    gcs_uri, temp_blob_name, effective_category, columns = prepare_shard_for_bq_load(
        blob_name, category, gcs_prefix, data_date, load_ts
    )
    # Re-check right before the load: streaming takes minutes, and a concurrent
    # run of the same date (orphaned request + retry) may have loaded this shard
    # in the meantime. Narrows the double-load race window to seconds.
    table_id = CATEGORY_TO_TABLE[effective_category]
    if blob_name in _get_loaded_shards(table_id, data_date):
        print(f"    {blob_name}: loaded concurrently by another run — skipping")
        GCS_CLIENT.bucket(BUCKET_NAME).blob(temp_blob_name).delete()
        return 0
    return load_shard_to_bronze(effective_category, gcs_uri, temp_blob_name, data_date, columns)


def _get_loaded_shards(table_id: str, data_date: date) -> set[str]:
    """Return the set of _source_filename values already in the Bronze partition for data_date.

    Used for idempotent restarts: if a shard is already loaded we skip it rather than
    WRITE_APPEND duplicates.  Queries are partition-pruned so cost is minimal.
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("data_date", "DATE", data_date),
    ])
    rows = BQ_CLIENT.query(
        f"SELECT DISTINCT _source_filename FROM `{table_id}` WHERE _data_date = @data_date",
        job_config=job_config,
    ).result()
    return {r[0] for r in rows if r[0]}


def _last_successful_data_date() -> date | None:
    rows = BQ_CLIENT.query(
        f"SELECT MAX(data_date) AS d FROM `{PROJECT}.gold.pipeline_log` WHERE status = 'SUCCESS'"
    ).result()
    return next(iter(rows)).d


def log_pipeline_run(
    run_id: str,
    run_date: date,
    gcs_prefix: str | None,
    data_date: date | None,
    status: str,
    row_counts: dict,
    error_message: str | None,
    started_at: datetime,
) -> None:
    """Write one pipeline_log row via INSERT DML.

    Plain DML instead of the streaming API: no streaming-buffer restrictions,
    no duplicate rows on retry, and no lost writes after table recreation.
    """
    sql = f"""
    INSERT INTO `{PROJECT}.gold.pipeline_log` (
        run_id, run_date, gcs_prefix, data_date, status,
        notes_rows, ratings_rows, status_history_rows, users_rows, requests_rows,
        error_message, started_at, completed_at
    ) VALUES (
        @run_id, @run_date, @gcs_prefix, @data_date, @status,
        @notes_rows, @ratings_rows, @status_history_rows, @users_rows, @requests_rows,
        @error_message, @started_at, CURRENT_TIMESTAMP()
    )
    """
    job_config = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("run_id", "STRING", run_id),
        bigquery.ScalarQueryParameter("run_date", "DATE", run_date),
        bigquery.ScalarQueryParameter("gcs_prefix", "STRING", gcs_prefix),
        bigquery.ScalarQueryParameter("data_date", "DATE", data_date),
        bigquery.ScalarQueryParameter("status", "STRING", status),
        bigquery.ScalarQueryParameter("notes_rows", "INT64", row_counts.get("notes", 0)),
        bigquery.ScalarQueryParameter("ratings_rows", "INT64", row_counts.get("ratings", 0)),
        bigquery.ScalarQueryParameter("status_history_rows", "INT64", row_counts.get("noteStatusHistory", 0)),
        bigquery.ScalarQueryParameter("users_rows", "INT64", row_counts.get("userEnrollment", 0)),
        bigquery.ScalarQueryParameter("requests_rows", "INT64", row_counts.get("batSignals", 0)),
        bigquery.ScalarQueryParameter("error_message", "STRING", error_message),
        bigquery.ScalarQueryParameter("started_at", "TIMESTAMP", started_at),
    ])
    BQ_CLIENT.query(sql, job_config=job_config).result()


def _log_safely(*args) -> None:
    """Write the pipeline_log row; never let a logging failure mask the pipeline outcome."""
    try:
        log_pipeline_run(*args)
    except Exception as log_exc:
        print(f"WARNING: failed to write pipeline_log: {log_exc}")


def run_pipeline(
    target_date: date | None = None,
    *,
    bronze_only: bool = False,
    gold_only: bool = False,
    allow_backfill: bool = False,
    allow_partial: bool = False,
) -> dict:
    """Run the Bronze → Gold pipeline for a given download date.

    Args:
        target_date: The download date used to derive the GCS prefix.
                     If None, resolves the latest available prefix automatically.
        bronze_only: Load Bronze partitions only (order-independent; used by the
                     parallel phase of the backfill).
        gold_only:   Skip Bronze loading; materialize Silver and load Gold from
                     the already-loaded Bronze partition (serial backfill phase).
        allow_backfill: Skip the freshness guard for intentional historical loads.
        allow_partial: Load whatever categories exist in the prefix instead of
                     hard-failing when some are missing (historical days where
                     the downloader only fetched part of the snapshot). Keep
                     this OFF for daily runs — a missing category there means
                     the downloader is broken and must not pass silently.
    """
    started_at = datetime.now(timezone.utc)
    run_date = date.today()
    run_id = uuid.uuid4().hex
    row_counts: dict[str, int] = {}
    gcs_prefix: str | None = None
    data_date: date | None = None

    try:
        # Step 1: Resolve prefix (inside try so resolution failures are logged too)
        if target_date is not None:
            gcs_prefix = resolve_prefix_for_date(target_date)
            if gcs_prefix is None:
                raise RuntimeError(f"No blobs in GCS for download date {target_date}")
            data_date = target_date - timedelta(days=3)
        else:
            gcs_prefix = get_latest_prefix()
            data_date = data_date_from_prefix(gcs_prefix)

        print(f"Pipeline starting: run_id={run_id}  prefix={gcs_prefix}  data_date={data_date}")

        # Step 2: Freshness guard — never regress Gold state by replaying an old
        # snapshot unintentionally; also catches a stalled downloader (the same
        # stale prefix resolving day after day).
        if not (allow_backfill or bronze_only):
            last = _last_successful_data_date()
            if last is not None and data_date <= last:
                raise RuntimeError(
                    f"data_date {data_date} is not newer than the last successful load ({last}). "
                    f"If this is an intentional historical load, pass allow_backfill."
                )

        # Step 3: Bronze — unzip each shard to temp GCS, load via native BQ load job.
        # Idempotency: shards already present in the Bronze partition are skipped so
        # a timed-out run can be safely resumed without truncating bronze.
        if not gold_only:
            blobs_by_category = list_blobs_for_prefix(gcs_prefix)
            print(f"Found blobs for prefix '{gcs_prefix}': {blobs_by_category}")
            missing = [cat for cat in CATEGORIES if cat not in blobs_by_category]
            if missing:
                if allow_partial:
                    print(f"WARNING: missing categories in GCS prefix '{gcs_prefix}': {missing} "
                          f"— loading the categories that exist (allow_partial)")
                else:
                    raise RuntimeError(f"Missing categories in GCS prefix '{gcs_prefix}': {missing}")

            print("\n[Bronze]")
            load_ts = datetime.now(timezone.utc).isoformat()
            for category in CATEGORIES:
                if category not in blobs_by_category:
                    row_counts[category] = 0
                    continue
                blob_names = blobs_by_category[category]
                table_id = CATEGORY_TO_TABLE[category]
                print(f"  Loading {category} ({len(blob_names)} shard(s))...")

                already_loaded = _get_loaded_shards(table_id, data_date)
                # Shards with a legacy header land in the legacy table — count
                # those as loaded too, or a retry would duplicate them there.
                legacy_table = CATEGORY_TO_TABLE.get(f"{category}_legacy")
                if legacy_table:
                    already_loaded |= _get_loaded_shards(legacy_table, data_date)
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

        if not bronze_only:
            # Step 4: Silver — materialize this date's snapshot (partition-pruned)
            print("\n[Silver]")
            materialize_silver(data_date)

            # Steps 5 & 6: SCD2 dims (each runs as a single transaction)
            print("\n[Gold — Dimensions]")
            merge_dim_notes(reference_date=data_date)
            merge_dim_users(reference_date=data_date)

            # Steps 7–9: Facts
            print("\n[Gold — Facts]")
            load_fact_ratings(reference_date=data_date)
            load_fact_note_status_snapshots(reference_date=data_date)
            load_fact_note_requests()

    except Exception as exc:
        print(f"\nPipeline FAILED:\n{traceback.format_exc()}")
        _log_safely(run_id, run_date, gcs_prefix, data_date, "FAILED",
                    row_counts, str(exc), started_at)
        raise

    # Step 10: Log success — outside the try so a logging hiccup can never
    # relabel a fully successful run as FAILED.
    status = "SUCCESS_BRONZE" if bronze_only else "SUCCESS"
    _log_safely(run_id, run_date, gcs_prefix, data_date, status,
                row_counts, None, started_at)
    print(f"\nPipeline complete ✓  run_id={run_id}  prefix={gcs_prefix}  data_date={data_date}")

    return {
        "status": status,
        "run_id": run_id,
        "gcs_prefix": gcs_prefix,
        "data_date": data_date.isoformat(),
        "row_counts": row_counts,
    }


def _request_flag(request_json, request_args, name: str) -> bool:
    if request_json and name in request_json:
        return bool(request_json[name])
    if request_args and name in request_args:
        return request_args[name].lower() in ("1", "true", "yes")
    return False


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

    result = run_pipeline(
        target_date=target_date,
        bronze_only=_request_flag(request_json, request_args, "bronze_only"),
        gold_only=_request_flag(request_json, request_args, "gold_only"),
        allow_backfill=_request_flag(request_json, request_args, "allow_backfill"),
        allow_partial=_request_flag(request_json, request_args, "allow_partial"),
    )
    return result


if __name__ == "__main__":
    import sys
    td = datetime.strptime(sys.argv[1], "%Y-%m-%d").date() if len(sys.argv) > 1 else None
    run_pipeline(target_date=td)
