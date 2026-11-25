# CLAUDE.md — X Community Notes Pipeline

Context for Claude sessions working in this repo. Read this before touching code, SQL, or GCP.

## What this project is

A BigQuery data warehouse of [X Community Notes](https://communitynotes.x.com/) public data for an academic research team (PI, Co-PI, PhD student, 2 RAs — **none are engineers**; they consume data through Power BI). The core research signal is `creator_type` (`'AI'` vs `'Human'` note authorship), derived from `user_enrollment.enrollmentState = 'apiEarnedIn'` and versioned with SCD2.

- **GCP project:** `birdwatch2025` · BigQuery datasets `bronze`/`silver`/`gold`/`gold_mock`/`gold_test` in `us-central1`
- **GCS bucket:** `gs://birdwatch_raw_data/` — in `northamerica-northeast1` (same region as the primary loader; see Architecture)
- **Docs:** `README.md` (architecture + operations), `sql/README.md` (full column-level schema reference), `schema.mermaid` (Gold ERD), `CODE_REVIEW.md` (the 2026-07 review that drove the current design)

## Architecture in one paragraph

Two HTTP Cloud Functions. `download-birdwatch-daily` (in `us-central1`, Scheduler: 8 AM ET) streams X's daily ZIP snapshots into GCS. `load-birdwatch-to-bigquery` (primary deployment in **`northamerica-northeast1`**, co-located with the bucket; Scheduler: `birdwatch-daily-load`, 2 PM ET) loads them through a medallion warehouse: **Bronze** (append-only STRING tables partitioned by `_data_date`), **Silver** (table functions `silver.<name>_at(DATE)` materialized per run into `silver.wrk_*` tables), **Gold** (SCD2 `dim_notes`/`dim_users` + 3 facts + 6 BI views + `pipeline_log`).

## Non-negotiable design decisions (do not regress these)

1. **The pipeline never reads the `silver.*` views.** The views filter to `MAX(_data_date)`, which BigQuery cannot partition-prune (full-table scan) and which breaks backfill correctness. The pipeline calls `silver.py::materialize_silver(data_date)` to build `silver.wrk_*` from the TVFs with a **literal date** (TVFs are inlined → prunes to one partition). The views exist only for ad-hoc human exploration.
2. **SCD2 runs as one transactional script job per dimension** (`scd2.py`): temp `src` table → `BEGIN TRANSACTION` → close changed (MERGE) → mark deleted (UPDATE) → insert a current row wherever one is missing → `COMMIT`. A crash can never strand a record without a current row. The "insert where missing" step also resurrects previously deleted keys.
3. **SCD2 intervals are half-open:** active for `valid_from <= d < valid_to`; `valid_to IS NULL` = current. Point-in-time queries: `valid_from <= d AND (valid_to IS NULL OR valid_to > d)`.
4. **Surrogate keys are `FARM_FINGERPRINT`, not sequences.** Dims: `FARM_FINGERPRINT(natural_key || '|' || valid_from)`. Facts: fingerprint of the natural dedup key. Deterministic, rerun-stable, concurrency-safe. Never reintroduce `MAX(sk) + ROW_NUMBER()`.
5. **Row hashes are `MD5(TO_JSON_STRING(STRUCT(...)))`** — unambiguous field boundaries, NULL ≠ `''`. Changing the hash formula makes every record look "changed" on the next run (full re-version) — only do it alongside a Gold rebuild.
6. **Bronze loads must set `quote_character=""`** (`bronze.py`). The source is unquoted TSV; BigQuery's default `"` quote silently merged ~28% of ratings rows before this was fixed. Any partition loaded before 2026-07-09 by old code is untrustworthy.
7. **Header validation** (`ingest.py`): exact match, OR the file header is a strict *prefix* of `EXPECTED_HEADERS` (older snapshot before X appended columns) → rows are NULL-padded. Anything else (rename/reorder/unknown) hard-fails on purpose.
8. **The loader function runs with `--max-instances=1` and `--concurrency=1`** in steady state — this is the SCD2 concurrent-run guard. It was temporarily raised for backfill Bronze fan-out; always set it back. **The active function is the northamerica-northeast1 deployment** (`https://load-birdwatch-to-bigquery-5yv47pfvuq-nn.a.run.app`); the us-central1 function still exists but the scheduler and backfill scripts target the NE one.
9. **Freshness guard:** `run_pipeline` refuses `data_date <=` last SUCCESS in `pipeline_log` unless `allow_backfill` is passed. Deletion marking is skipped (with a warning) if the source snapshot shrank >20% vs current dim (truncated-file guard).
10. **Idempotency:** Bronze shard loads check `_source_filename` per partition and skip already-loaded shards — interrupted runs and retries are safe and resumable. Preserve this in any refactor.

## The `download-birdwatch-daily` service is off-limits

The user has explicitly and repeatedly instructed: **do not modify `services/download-birdwatch-daily/`** (code or its scheduler). It still writes legacy `MMDD-MMDD-` blob names; the loader's `ingest.py` handles both that and `YYYYMMDD-YYYYMMDD-` and compares prefixes as real dates (year-boundary safe). Known accepted risk: MMDD names collide/overwrite after 12 months.

## Front-end (`front-end/`)

- React + TS + Vite dashboard, static JSON only (`front-end/public/`) — no backend, no BigQuery. Start at `front-end/README.md`; every `front-end/src/` folder has a README.
- **Two data paths that must never be mixed:** pages 1–3 use a 1,000-note sample via `useCommunityNotes`; pages 4–5 (AI vs. Human, Language & Topic) load their own July 14–20 aggregate files and validate totals on load.
- `npm run lint` (tsc) and `npm run build` must pass. `front-end/node_modules/` and `dist/` are git-ignored.

## Key commands

```bash
# Deploy the loader — PRIMARY: northamerica-northeast1 (co-located with bucket, 6× faster)
cd services/load-birdwatch-to-bigquery
gcloud functions deploy load-birdwatch-to-bigquery \
    --gen2 --runtime=python311 --region=northamerica-northeast1 \
    --source=. --entry-point=load_birdwatch_to_bigquery \
    --trigger-http --timeout=3600s --memory=4096MB --cpu=4 \
    --concurrency=1 --max-instances=1 --project=birdwatch2025
# (us-central1 deploy is the same command with --region=us-central1; kept in sync but not primary)

# DDL (order matters; 03/04 are CREATE OR REPLACE → wipes Gold + pipeline_log)
bq query --project_id=birdwatch2025 --use_legacy_sql=false < sql/02_silver.sql

# Run one date manually (function): body {"date":"YYYY-MM-DD"} = DOWNLOAD date (data date = -3 days)
# Optional flags: bronze_only, gold_only, allow_backfill, allow_partial
gcloud scheduler jobs run birdwatch-daily-load --location=us-central1 --project=birdwatch2025

# Backfill via GCE VM (strongly preferred — data stays in GCP, VM is co-located with bucket)
# VM: backfill-driver in northamerica-northeast1-a; FUNCTION_URL env var targets NE function
FUNCTION_URL=https://load-birdwatch-to-bigquery-5yv47pfvuq-nn.a.run.app
bash infra/backfill_bronze_via_function.sh <dates_file> <results_log> [parallel=3]   # Bronze: parallel OK
bash infra/backfill_gold_via_function.sh <dates_file> <results_log>                   # Gold: STRICTLY serial
```

## Current data state (as of 2026-07-23)

- **Full backfill complete:** Gold covers data dates **2026-01-01 → 2026-07-20** (Bronze + Gold). Validation clean: 0 duplicate `is_current`, 0 real broken SCD2 chains, 166 SUCCESS in pipeline_log, 182.9M `fact_ratings`, 458.8M `fact_note_status_snapshots`.
- **Gold dim coverage:** 2.9M distinct notes, 1.5M distinct users; SCD2 version history from 2026-01-01. The 402/19 "broken chains" in dim_notes/dim_users are all legitimate deletion→resurrection gaps (`is_deleted=TRUE` before the gap).
- **21 data dates excluded from Gold** (no source blobs or missing categories): no-blob dates 01-09, 02-07, 02-08, 02-09, 04-30, 05-01, 05-07, 05-08, 05-15, 05-16; partial-category dates 01-27, 01-28, 01-31, 02-01, 02-02, 02-04, 02-06, 02-10, 03-20, 05-20, 05-22. SCD2 spans these as unchanged intervals — correct.
- **`gold_test` dataset** = snapshot of the original 7-day subset (data dates 2026-06-30 → 2026-07-06) taken before truncation. Safe to drop once the full backfill is validated.
- **`bronze.note_requests_legacy`** = early-2026 batSignals data in the legacy 4-column schema (`userId, tweetId, createdAtMillis, sourceLink`). Modern batSignals loads into `bronze.note_requests`. The Gold `fact_note_requests` table currently only covers the modern schema dates.
- **Bronze duplicates (non-blocking):** Due to orphaned-request race conditions during the Bronze backfill, the ratings table has ~26B extra rows. Silver TVFs deduplicate by natural key so Gold is correct. Bronze cleanup is deferred.
- **Scheduler** (`birdwatch-daily-load`, 2 PM ET): repointed to NE function, ready to re-enable. Daily runs pick up the latest available GCS prefix automatically (no hardcoded date).

## Gotchas learned the hard way

- **Killing a local `curl` does NOT stop the Cloud Run request** — it keeps running server-side up to the 3600s timeout, holding the instance (new requests get 429 "no available instance"). To shed stuck instances, roll a new revision: `gcloud run services update load-birdwatch-to-bigquery --region=northamerica-northeast1 --update-labels=force-restart=rN`.
- **tmux sessions on the VM can die** (VM restart, tmux server crash). Always check `tmux list-sessions` before assuming a long-running job is still alive. Use `~/gold_results.log` / `~/catchup_bronze_results.log` as ground truth for what completed.
- **Bronze `row_counts=0` in SUCCESS_BRONZE response** does not mean no rows were loaded — it means all shards were already present (idempotency skip). Verify actual row counts directly in BigQuery.
- Long-running local Python buffers stdout when piped — run with `python3 -u`.
- `bq query` on `INFORMATION_SCHEMA.JOBS` needs `listAll`; use `JOBS_BY_USER` instead.
- Old ratings shards are ~5M rows; current ones ~22M rows/shard, 8 shards/day (~223M-row daily snapshots, cumulative full files). January days have up to 20 shards.
- `_temp/` in the bucket has a 1-day delete lifecycle rule (`infra/gcs_temp_lifecycle.json`) — don't park anything there.
- `EXPECTED_HEADERS` in `ingest.py` is the single source of truth for source columns; `bronze.py` imports it. Don't duplicate column lists.
- `pipeline_log.run_id` is a STRING uuid; statuses are `SUCCESS` / `SUCCESS_BRONZE` / `FAILED`. Log writes use INSERT DML, never the streaming API.
- No pandas anywhere in the loader — keep `requirements.txt` at 3 packages.
