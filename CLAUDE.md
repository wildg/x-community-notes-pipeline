# CLAUDE.md — X Community Notes Pipeline

Context for Claude sessions working in this repo. Read this before touching code, SQL, or GCP.

## What this project is

A data platform for [X Community Notes](https://communitynotes.x.com/) public data, built for an academic research team (PI, Co-PI, PhD student, 2 RAs; **none are engineers**). The core research signal is `creator_type` (`'AI'` vs `'Human'` note authorship), derived from `user_enrollment.enrollmentState = 'apiEarnedIn'` and versioned with SCD2.

Phase 1 (to 2026-07) built a BigQuery medallion warehouse. **That warehouse was deleted on 2026-11-03 and not restored.** Phase 2 (Nov 2026) runs locally from the raw ZIPs: see "Current state" and "Phase 2" below before assuming anything on GCP exists. Power BI was planned but never built.

- **GCP project:** `birdwatch2025`. BigQuery datasets: none left (were `bronze`/`silver`/`gold`/`gold_mock`/`gold_test` in `us-central1`)
- **GCS bucket:** `gs://birdwatch_raw_data/` in `northamerica-northeast1`. Intact and still growing.
- **Docs:** `README.md` (status, Phase 2 map, Phase 1 architecture + operations), `local/README.md`, `classification/{language,topic}/README.md`, `front-end/README.md`, `sql/README.md` (column-level schema reference), `schema.mermaid` (Gold ERD), `CODE_REVIEW.md` (the 2026-07 review that drove the Phase 1 design)
- **Phase 2 scope (master doc):** `Documents/Phase2_Revised_Scope_and_Approach.md`. `Documents/` is git-ignored, local only.
- **Writing style:** prose deliverables and docs follow `styling-guide.md` (short sentences, active voice, **no em-dashes**).

## Architecture in one paragraph (Phase 1 design)

Only the download half exists today. Two HTTP Cloud Functions. `download-birdwatch-daily` (in `us-central1`, Scheduler: 8 AM ET) streams X's daily ZIP snapshots into GCS. `load-birdwatch-to-bigquery` (primary deployment in **`northamerica-northeast1`**, co-located with the bucket; Scheduler: `birdwatch-daily-load`, 2 PM ET) loads them through a medallion warehouse: **Bronze** (append-only STRING tables partitioned by `_data_date`), **Silver** (table functions `silver.<name>_at(DATE)` materialized per run into `silver.wrk_*` tables), **Gold** (SCD2 `dim_notes`/`dim_users` + 3 facts + 6 BI views + `pipeline_log`).

## Non-negotiable design decisions (do not regress these)

They bind any rebuild of the BigQuery pipeline. `local/` follows 3, 5, 6 and 7 in DuckDB and reuses the Silver dedup logic straight from `sql/02_silver.sql`.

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

## Current state (checked live 2026-11-24)

- **Running:** `download-birdwatch-daily` (redeployed unchanged 2026-10-21) and scheduler `birdwatch-daily-download`. The bucket holds daily snapshots for data dates 2025-12-29 to 2026-11-21 at the root, plus 160 snapshots for 2025-07-11 to 2025-12-28 under `2025/`.
- **Gone:** the loader function (both regions, found deleted 2026-09-27) and every BigQuery dataset (deleted 2026-11-03 by a project owner; UNDROP window closed). Gold SCD2 history and `pipeline_log` are lost for good. Scheduler `birdwatch-daily-load` is PAUSED and points at nothing.
- **Left over:** VM `backfill-driver` is still RUNNING and no longer needed. Ask the user before stopping or deleting it.
- **GCP state changes without notice.** Re-check with `gcloud functions list`, `bq ls` and `gcloud storage ls` before acting.
- **Raw data gaps (permanent; X's CDN keeps ~7 days).** No blobs for 2026 data dates 01-09, 02-07..02-09, 04-30, 05-01, 05-07, 05-08, 05-15, 05-16, 08-24..08-28, 09-07..10-11, 10-22, 10-23, 10-25, 11-03. Partial categories on 01-27, 01-28, 01-31, 02-01, 02-02, 02-04, 02-06, 02-10, 03-20, 05-20, 05-22. Files are cumulative, so any one good snapshot still holds every note back to 2021.
- **What Phase 1 Gold held before deletion** (useful for sanity checks): data dates 2026-01-01 to 2026-07-20, 2.9M notes, 1.5M users, 182.9M `fact_ratings`, 458.8M `fact_note_status_snapshots`, 0 duplicate `is_current`.

## Phase 2 (Nov 2026): local work, no GCP compute

Four deliverables, due end of November 2026. All run on a laptop with the repo's `.venv/`. Outputs go to `exports/` and raw downloads to `data/raw/` (both git-ignored).

- **`local/`**: DuckDB rebuild from raw ZIPs. `build_week.py` makes the Gold-shaped week export `exports/week_2026-07-14_2026-07-20/`; `build_corpus.py` makes `exports/corpus_2026-11-04/notes_corpus.parquet` (3,288,947 notes). `common.py` reads `EXPECTED_HEADERS` and SCD2 tracked columns from the loader with `ast` and transpiles `sql/02_silver.sql` with `sqlglot`. Do not copy those lists into `local/`.
- **`classification/language/`** (Deliverable 1): lingua + fastText + langdetect, plain two-of-three vote, else `und`. The fastText fallbacks were dropped on 2026-11-30 by the user's decision; do not bring them back unasked. Run on the week and the full corpus. Fresh blind review: 99.15% weighted accuracy. Known weak spots (languages only fastText knows can never win, short Japanese notes going to `und`) are open decisions for the user.
- **`classification/topic/`** (Deliverable 2): e5-base embeddings + logistic regression, 11 topics + `other` + `unclear` (taxonomy v2.1, not yet PI-reviewed). Run on the week only. 70.5% accuracy, macro-F1 0.651, misses the 0.75 gate. How to fix it is an open decision for the user/PI; do not pick one unasked.
- **Deliverable 3** (agent methodology doc) and **Deliverable 4** (React app) are owned by Tala. `front-end/` is the current Deliverable 4 prototype.
- **No human validation step.** Classification must run end to end without RAs checking labels. Use blind Claude Code reviews instead, and label them as model-made.

## Front-end (`front-end/`)

- React + TS + Vite dashboard, static JSON only (`front-end/public/data/`). No backend, no BigQuery. Start at `front-end/README.md`; every `front-end/src/` folder has a README.
- **Data comes from `local/build_dashboard_data.py`** (reads `exports/`, ~3 s, checks every total against its source). Do not hand-edit the JSON.
- **Corpus data:** Overview, AI vs. Human and the language charts use full-corpus aggregates (`corpus_overview.json`, `corpus_language.json`). Explore Notes and Top Tweets use every note from the last 30 days of the same snapshot (`notes_recent/`, ~74 MB, committed, loaded only when those pages open). Commit a rebuild only when the data really changes; each one adds ~29 MB to git history.
- **Week data:** the topic section uses `week_topics.json` (July 14–20 week), because topics have only been run there. Never add or compare its counts with corpus counts.
- `npm run lint` (tsc) and `npm run build` must pass. `front-end/node_modules/` and `dist/` are git-ignored.

## Key commands

Phase 2 (local; run from the repo root):

```bash
# Raw ZIPs for one day -> data/raw/<MMDD_download>-<MMDD_data>/
gcloud storage cp 'gs://birdwatch_raw_data/0716-0713-*' data/raw/0716-0713/
.venv/bin/python local/build_week.py --start 2026-07-14 --end 2026-07-20
.venv/bin/python local/build_corpus.py --date 2026-11-04
.venv/bin/python local/build_dashboard_data.py   # front-end JSON from exports/ (corpus + week)

.venv/bin/python -m unittest discover -s classification/language/tests
.venv/bin/python -m unittest discover -s classification/topic/tests
.venv/bin/python classification/language/classify.py [--input <parquet>]   # default: the week
.venv/bin/python classification/topic/classify.py [--input <parquet>]      # corpus: ~3 h of embedding

cd front-end && npm install && npm run lint && npm run build && npm run dev   # http://localhost:3000
```

Phase 1 (only for a rebuild; none of these targets exist now):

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

## Lessons from the Phase 1 backfill (for any rebuild)

- SCD2 spans skipped dates as unchanged intervals. That is correct. "Broken chains" after a skipped date are legitimate when the row before the gap has `is_deleted=TRUE` (deletion then resurrection).
- `batSignals` has had 4 schemas. The legacy 4-column one (`userId, tweetId, createdAtMillis, sourceLink`, data dates up to 2026-01-06) went to a separate `bronze.note_requests_legacy`; Gold `fact_note_requests` covered only the modern schema.
- Parallel Bronze fan-out plus client retries left orphaned requests that loaded shards twice (~26B extra ratings rows). Silver dedup by natural key kept Gold correct. Prefer fewer parallel requests over relying on that.
- 11 truncated ratings ZIPs were salvaged with `infra/zip_scan_and_salvage.py`; originals are under `corrupt/` in the bucket.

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
- **`ingest.py` would reject current `noteStatusHistory` files.** X appended `timestampMillisAbovePcrhThreshold` after July 2026, and the strict header check hard-fails on unknown columns. `local/common.py` accepts new trailing columns. A redeployed loader needs `EXPECTED_HEADERS` updated first.
- Classification outputs key on (`note_id`, `summary_md5`), never `note_id` alone. Note text can change between versions.
- `fasttext` / `fasttext-numpy2` have no Python 3.13 arm64 wheel; the language code uses `fasttext-predict`.
- `classification/topic/label_claude.py` calls `claude -p` from inside a Claude Code session. That only works because it strips the `CLAUDECODE` / `CLAUDE_CODE_*` / `CLAUDE_PID` env vars; keep that if you edit it. It stops cleanly at the subscription usage limit and resumes on rerun.
