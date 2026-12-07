# X Community Notes Pipeline

An academic research data warehouse for [X (Twitter) Community Notes](https://communitynotes.x.com/) data. Pulls daily public snapshots from X, stages them in Google Cloud Storage, and loads them into a BigQuery medallion warehouse (Bronze → Silver → Gold) with SCD Type 2 history for notes and contributors.

**GCP Project:** `birdwatch2025` | **Functions/BigQuery region:** `us-central1` | **GCS bucket region:** `northamerica-northeast1`

> **Status (checked 2026-11-24): the BigQuery warehouse no longer exists.** All datasets were deleted on 2026-11-03 and were not restored. The loader function is gone too. Only the download half still runs, so the raw ZIPs in `gs://birdwatch_raw_data` keep growing. Phase 2 work runs locally instead (see [Phase 2: Local Work](#phase-2-local-work)). The pipeline sections below describe the Phase 1 design. Keep them as the reference for any rebuild.

---

## Table of Contents

- [Current Status](#current-status)
- [Phase 2: Local Work](#phase-2-local-work)
- [Architecture](#architecture)
- [Data Sources](#data-sources)
- [Medallion Layers](#medallion-layers)
- [SCD Type 2 — How History Works](#scd-type-2--how-history-works)
- [Reliability Design](#reliability-design)
- [Services](#services)
- [Running the Pipeline](#running-the-pipeline)
- [Querying: Worked Examples](#querying-worked-examples)
- [Historical Backfill](#historical-backfill)

---

## Current Status

| Component | State |
| --- | --- |
| `download-birdwatch-daily` + scheduler `birdwatch-daily-download` | Running. Redeployed unchanged on 2026-10-21. |
| `gs://birdwatch_raw_data` | Intact. Daily snapshots for data dates 2025-12-29 to 2026-11-21 at the root, and 160 snapshots for 2025-07-11 to 2025-12-28 in `2025/`. |
| `load-birdwatch-to-bigquery` | Deleted (both regions). Scheduler `birdwatch-daily-load` is paused. |
| BigQuery `bronze`, `silver`, `gold`, `gold_mock`, `gold_test` | Deleted 2026-11-03. Gold history and `pipeline_log` are lost. |
| VM `backfill-driver` | Still running. Not needed any more. |
| Power BI | Never built. |

**Raw data gaps.** X keeps files on its CDN for about 7 days, so missed downloads are lost for good.

- No blobs for data dates 01-09, 02-07 to 02-09, 04-30, 05-01, 05-07, 05-08, 05-15, 05-16, 08-24 to 08-28, 09-07 to 10-11, 10-22, 10-23, 10-25 and 11-03 (all 2026).
- Some categories missing on 01-27, 01-28, 01-31, 02-01, 02-02, 02-04, 02-06, 02-10, 03-20, 05-20 and 05-22.
- Each file is a cumulative snapshot, so one good day still holds every note back to 2021. Only the day-by-day change history is lost.

---

## Phase 2: Local Work

Phase 2 (November 2026) runs on a laptop with no GCP compute. It has four deliverables: language classification, topic classification, an agent methodology document and a React app. The scope document is `Documents/Phase2_Revised_Scope_and_Approach.md`. The `Documents/` folder is git-ignored and kept locally.

| Folder | What it is | State |
| --- | --- | --- |
| [`local/`](local/README.md) | Rebuilds Gold-shaped exports from the raw ZIPs with DuckDB, reusing the loader's headers, tracked columns and Silver SQL | Week 2026-07-14 to 07-20 and the 2026-11-04 corpus (3.29M notes) built |
| [`classification/language/`](classification/language/README.md) | Deliverable 1. Three language detectors vote. | Run on the week and the full corpus. Fresh review: 99.15% weighted accuracy. |
| [`classification/topic/`](classification/topic/README.md) | Deliverable 2. Embeddings plus logistic regression over 11 topics. | Run on the week. 70.5% accuracy, misses the 0.75 macro-F1 gate. Next step undecided. |
| [`front-end/`](front-end/README.md) | Deliverable 4 prototype. React + TypeScript + Vite, static JSON only. | 5 pages on the full corpus, the last 30 days of notes, and July-week topics. Lint and build pass. |

Outputs go to `exports/` (git-ignored). Raw downloads go to `data/raw/` (git-ignored). Python tools use the repo's `.venv/`.

**Front-end in one paragraph.** `local/build_dashboard_data.py` turns the exports into JSON in `front-end/public/data/`. Overview, AI vs. Human and the language charts use aggregate counts for all 3.29M corpus notes. Explore Notes and Top Tweets list every note from the last 30 days of the snapshot. Topic charts use the July 14 to 20, 2026 week only, because topics have only been run there; never mix those counts with corpus counts. Run it with `.venv/bin/python local/build_dashboard_data.py`, then `cd front-end && npm install && npm run dev`. Each `front-end/src/` folder has its own README.

---

## Architecture

```
X Community Notes public data (ton.twimg.com)
        │
        ▼
Cloud Scheduler: birdwatch-daily-download (8 AM ET)
        │
        ▼
Cloud Function: download-birdwatch-daily          ── streams ZIPs to GCS
        │
        ▼
GCS: gs://birdwatch_raw_data/
        │  {MMDD_download}-{MMDD_data}-{type}-{shard:05d}.zip
        ▼
Cloud Scheduler: birdwatch-daily-load (2 PM ET)
        │
        ▼
Cloud Function: load-birdwatch-to-bigquery
        │
        │ 1. Resolve GCS prefix
        │ 2. Freshness guard (refuse to re-load an old data date)
        │ 3. BRONZE   append raw shards (idempotent — loaded shards skipped)
        │ 4. SILVER   materialize silver.wrk_* for this exact data date
        │ 5. GOLD     SCD2 dims (single transaction each) + 3 fact loads
        │ 6. LOG      one row in gold.pipeline_log (INSERT DML)
        ▼
BigQuery: birdwatch2025.{bronze, silver, gold}
        │
        ▼
Power BI semantic model (connects to gold.* tables and v_* views)
```

As of 2026-11-24 only the top half runs (download to GCS). The loader, BigQuery and Power BI steps do not exist. See [Current Status](#current-status).

---

## Data Sources

X publishes five TSV datasets daily at `https://ton.twimg.com/birdwatch-public-data/{YYYY}/{MM}/{DD}/`. Every file is a **cumulative full snapshot** (all history to date), not a daily delta — which is why the warehouse diffs consecutive snapshots to build history.

| File pattern | Rows represent | Shards/day | Bronze table |
|---|---|---|---|
| `notes-{N}.zip` | Community notes written on tweets | ~3 | `bronze.notes` |
| `ratings-{N}.zip` | Contributor ratings on notes | ~8 (up to 20 in older snapshots) | `bronze.ratings` |
| `noteStatusHistory-{N}.zip` | Scoring algorithm output per note | 1 | `bronze.note_status_history` |
| `userEnrollment-{N}.zip` | Contributor enrollment state | 1 | `bronze.user_enrollment` |
| `batSignals-{N}.zip` | Note requests (tweets flagged for notes) | 1 | `bronze.note_requests` |

**Blob naming:** `{MMDD_download}-{MMDD_data}-{type}-{shard:05d}.zip`, e.g. `0703-0630-ratings-00003.zip` = downloaded July 3, data dated June 30. The data date is always the download date minus 3 days. The loader also understands a year-qualified `YYYYMMDD-YYYYMMDD-` form and compares prefixes as real dates, so "latest prefix" resolution is correct across year boundaries.

**Schema drift is real and handled.** X appends new columns over time (e.g. `isCollaborativeNote` on notes and `suggestion`/`suggestionId` on ratings appeared during 2026). Older files whose header is a strict *prefix* of the current schema load fine — missing trailing columns become NULL. A renamed, reordered, or unknown column fails the run loudly instead of scrambling data. One known break: January 2026 `batSignals` files use an entirely different old schema and are currently refused (see [Historical Backfill](#historical-backfill)).

---

## Medallion Layers

### Bronze — `birdwatch2025.bronze`

Raw landing zone. Append-only, never truncated in normal operation; each run adds one `_data_date` partition per table. All source columns stored as `STRING` exactly as they appear in the TSV — typing mistakes can never corrupt the landing copy, and Silver/Gold can always be rebuilt from Bronze without re-downloading.

Every row carries four ETL metadata columns: `_gcs_prefix`, `_data_date` (partition key), `_load_timestamp`, `_source_filename`. The last one powers idempotent restarts: a resumed run skips shards whose filename is already present in the partition.

### Silver — `birdwatch2025.silver`

The cleaning layer, defined once per dataset as a **table function** and consumed two ways:

- **`silver.<name>_at(snapshot_date DATE)`** — the transform itself: type casting (`SAFE_CAST`), snake_case renaming, deduplication with a deterministic tie-break, sentinel handling (`'1'`, `'-1'`, `''` → NULL), and the `creator_type` derivation. Called with a literal date, BigQuery inlines it and **prunes the scan to a single Bronze partition**.
- **`silver.wrk_<name>`** — physical tables the pipeline materializes each run for the exact date being processed. Every Gold statement reads these small single-snapshot tables, never the raw partitions.

There are also convenience views (`silver.notes`, etc.) showing the *latest* snapshot for ad-hoc exploration. **They cannot be partition-pruned and are never used by the pipeline** — a full scan of `bronze.ratings` is tens of billions of rows once history accumulates.

### Gold — `birdwatch2025.gold`

The BI-ready star schema (full column reference: [`sql/README.md`](sql/README.md), ERD: [`schema.mermaid`](schema.mermaid)):

| Object | Kind | Grain / key |
|---|---|---|
| `dim_notes` | SCD2 dimension | one row per *version* of each note (`note_id`) |
| `dim_users` | SCD2 dimension | one row per *version* of each contributor (`participant_id`) |
| `fact_ratings` | append-only fact | `(note_id, rater_participant_id)` |
| `fact_note_status_snapshots` | append-only fact | `(note_id, timestamp_minute_of_final_scoring_output)` |
| `fact_note_requests` | upserted fact | `tweet_id` |
| `v_current_note_status`, `v_weekly_note_counts`, `v_publication_funnel`, `v_rater_lifecycle`, `v_top_tweets_by_notes`, `v_contributor_score_panel` | BI views | see `sql/README.md` |
| `pipeline_log` | ops table | one row per pipeline run |

A `gold_mock` dataset (`sql/06_gold_mock.sql`) mirrors the Gold schema with a small hand-built scenario for Power BI development.

---

## SCD Type 2 — How History Works

When a tracked attribute of a note or user changes between daily snapshots, the old row is closed and a new version row is inserted. Example — a note whose author flips from Human to AI enrollment on July 3:

| note_id | creator_type | valid_from | valid_to | is_current |
|---|---|---|---|---|
| 1934… | Human | 2026-06-30 | 2026-07-03 | false |
| 1934… | AI | 2026-07-03 | *NULL* | true |

**Semantics you must know to query this correctly:**

- Intervals are **half-open**: a version is active for `valid_from <= d < valid_to`. `valid_to IS NULL` means current. "State as of July 1" is therefore:

  ```sql
  SELECT * FROM `birdwatch2025.gold.dim_notes`
  WHERE valid_from <= '2026-07-01'
    AND (valid_to IS NULL OR valid_to > '2026-07-01');
  ```

- **Change detection** compares a row hash — `MD5(TO_JSON_STRING(STRUCT(<tracked columns>)))` — so field boundaries are unambiguous and NULL is distinct from empty string.
- **Surrogate keys** are `FARM_FINGERPRINT(natural_key || '|' || valid_from)`: deterministic (re-running a date regenerates the same key), collision-safe under concurrency, intentionally *not* sequential.
- **Deletions** are logical: a record present in Gold but missing from the day's snapshot gets `is_deleted = TRUE` and a closed interval. If it later reappears, a fresh current version is inserted automatically.
- `creator_type` on `dim_notes` comes from joining the author to that day's `user_enrollment` snapshot (`apiEarnedIn` → `'AI'`, missing → `'Unknown'`, else `'Human'`) — so an author's enrollment change versions their notes too, which is exactly what the research needs.

---

## Reliability Design

Lessons from the July 2026 code review (`CODE_REVIEW.md`), all implemented:

- **Atomicity:** each dimension's SCD2 steps run inside one `BEGIN TRANSACTION … COMMIT` script job — a mid-run crash can't strand records without a current row.
- **Idempotency everywhere:** Bronze skips already-loaded shards; SCD2 re-runs of a date are no-ops; fact loads dedup on natural keys. Any date can be retried safely.
- **Freshness guard:** the pipeline refuses to load a `data_date` older than the last success unless explicitly told it's a backfill — no accidental history rewrites, and a stalled downloader surfaces as a failure instead of silent staleness.
- **Mass-delete guard:** if a source snapshot shrinks >20% vs the current dimension (truncated upstream file), deletion marking is skipped with a loud warning.
- **Quote-safe loading:** Bronze load jobs set `quote_character=""` — the TSVs are unquoted, and BigQuery's default `"` handling was silently merging ~28% of ratings rows before this fix.
- **Bounded memory:** ZIPs are streamed from GCS (seekable reader → line processor → GZIP → GCS), never held in RAM; a shard costs ~100 MB regardless of size.
- **Cost control:** every pipeline scan is partition-pruned via the literal-date TVFs; `fact_ratings` loads are watermark-filtered (`created_at >= last loaded − 7 days`) so the daily anti-join touches a window, not 220M+ rows.
- **Single-flight:** the loader runs with `max-instances=1`/`concurrency=1` so two pipeline runs can never interleave SCD2 writes.
- **Ops trail:** every run writes `pipeline_log` (uuid `run_id`, status `SUCCESS`/`SUCCESS_BRONZE`/`FAILED`, per-category row counts, error message) via plain INSERT DML.

---

## Services

### `services/download-birdwatch-daily/`

Cloud Function, 8 AM ET daily (scheduler `birdwatch-daily-download`). Probes X's CDN for that day's shards and streams them to GCS. **Intentionally unchanged by recent work.** Deployed and running.

### `services/load-birdwatch-to-bigquery/`

Cloud Function (gen2, 4 vCPU / 4 GB / 60 min / max 1 instance), 2 PM ET daily (scheduler `birdwatch-daily-load`). **Deleted; found gone on 2026-09-27 in both regions.** The code is still the source of truth for column lists and SCD2 rules; `local/common.py` reads them from here.

| File | Purpose |
|---|---|
| `main.py` | Entry point + orchestration. HTTP body: `{"date": "YYYY-MM-DD"}` (download date; optional) plus optional booleans `bronze_only`, `gold_only`, `allow_backfill`. Generates `run_id`, enforces the freshness guard, writes `pipeline_log`. |
| `ingest.py` | Prefix resolution (legacy + year-qualified), streamed ZIP→GZIP-TSV shard preparation, header validation with NULL-padding for older prefixes. `EXPECTED_HEADERS` here is the single source of truth for source columns. |
| `bronze.py` | Native GCS→BigQuery load jobs (`WRITE_APPEND`, `quote_character=""`), temp-file cleanup. |
| `silver.py` | Materializes `silver.wrk_*` from the TVFs for one literal date; fails on empty snapshots. |
| `scd2.py` | Transactional SCD2 for both dimensions (temp src table, JSON-struct hash, fingerprint keys, delete guard). |
| `load_facts.py` | Watermarked `fact_ratings` insert; snapshot insert; `fact_note_requests` MERGE. |
| `backfill.py` | Two-phase historical replay (see below). |
| `requirements.txt` | Just `functions-framework`, `google-cloud-bigquery`, `google-cloud-storage`. |

### `infra/`

| File | Purpose |
|---|---|
| `gcs_temp_lifecycle.json` | Bucket lifecycle rule: delete `_temp/**` after 1 day (applied). |
| `backfill_bronze_via_function.sh` | Drives Bronze backfill *through the Cloud Function* so terabytes of shard data stay inside GCP. Resumable (skips dates already logged 200), patient retries on 429/timeouts. |
| `backfill_gold_via_function.sh` | Drives the Gold replay through the function, one date at a time, strictly in order. Halts on the first failure. |
| `zip_scan_and_salvage.py` | Finds truncated ZIPs in the bucket and rebuilds them from the recoverable rows. Originals go to `corrupt/` first. |

Phase 2 folders (`local/`, `classification/`, `front-end/`) are described in [Phase 2: Local Work](#phase-2-local-work).

---

## Running the Pipeline

### First-time setup

```bash
# 1. Datasets
bq mk --dataset --location=us-central1 birdwatch2025:bronze
bq mk --dataset --location=us-central1 birdwatch2025:silver
bq mk --dataset --location=us-central1 birdwatch2025:gold

# 2. DDL, in order. CAUTION: 03/04 are CREATE OR REPLACE — they wipe Gold + pipeline_log.
bq query --use_legacy_sql=false < sql/01_bronze.sql
bq query --use_legacy_sql=false < sql/02_silver.sql          # table functions + views
bq query --use_legacy_sql=false < sql/03_gold_dimensions.sql
bq query --use_legacy_sql=false < sql/04_gold_facts.sql
bq query --use_legacy_sql=false < sql/05_gold_views.sql

# 3. Bucket lifecycle rule for loader temp files
gsutil lifecycle set infra/gcs_temp_lifecycle.json gs://birdwatch_raw_data

# 4. Deploy the loader
cd services/load-birdwatch-to-bigquery
gcloud functions deploy load-birdwatch-to-bigquery \
    --gen2 --runtime=python311 --region=us-central1 \
    --source=. --entry-point=load_birdwatch_to_bigquery \
    --trigger-http --timeout=3600s --memory=4096MB --cpu=4 \
    --concurrency=1 --max-instances=1 --project=birdwatch2025

# 5. Daily trigger (no retries — retrying a partially-run SCD2 date must be a human decision)
#    <PROJECT_NUMBER>: gcloud projects describe birdwatch2025 --format='value(projectNumber)'
gcloud scheduler jobs create http birdwatch-daily-load \
    --location=us-central1 --schedule="0 14 * * *" --time-zone="America/New_York" \
    --uri="https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
    --http-method=POST --attempt-deadline=1800s \
    --oidc-service-account-email=<PROJECT_NUMBER>-compute@developer.gserviceaccount.com
```

### Trigger a load manually

```bash
# Normal daily run (latest prefix, freshness-guarded)
gcloud scheduler jobs run birdwatch-daily-load --location=us-central1

# Specific date / phases via curl — "date" is the DOWNLOAD date (data date = −3 days)
curl -X POST "https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-07-09", "gold_only": true, "allow_backfill": true}'
```

### Monitor

```bash
gcloud functions logs read load-birdwatch-to-bigquery --region=us-central1 --gen2 --limit=50
```

```sql
-- Run history (statuses: SUCCESS | SUCCESS_BRONZE | FAILED)
SELECT run_date, data_date, status, ratings_rows, error_message, started_at, completed_at
FROM `birdwatch2025.gold.pipeline_log`
ORDER BY started_at DESC LIMIT 10;

-- Integrity invariants — both must return 0 rows, always
SELECT note_id FROM `birdwatch2025.gold.dim_notes`
WHERE is_current GROUP BY note_id HAVING COUNT(*) > 1;
SELECT participant_id FROM `birdwatch2025.gold.dim_users`
WHERE is_current GROUP BY participant_id HAVING COUNT(*) > 1;
```

---

## Querying: Worked Examples

These need a rebuilt warehouse. For one week, Gold-shaped Parquet versions of the core tables sit in `exports/week_2026-07-14_2026-07-20/`. Query them with DuckDB (see [`local/README.md`](local/README.md)).

**AI vs Human note production (current notes):**

```sql
SELECT creator_type, COUNT(*) AS notes
FROM `birdwatch2025.gold.dim_notes`
WHERE is_current
GROUP BY creator_type;
-- 2026-07-10 result: AI 168,456 · Human 2,696,658 · plus Unknown
```

**A note's full version history:**

```sql
SELECT valid_from, valid_to, is_current, is_deleted, creator_type, classification
FROM `birdwatch2025.gold.dim_notes`
WHERE note_id = 1934567890123456789
ORDER BY valid_from;
```

**How many notes changed per day (SCD2 heartbeat):**

```sql
SELECT valid_from, COUNT(*) AS new_versions
FROM `birdwatch2025.gold.dim_notes`
GROUP BY valid_from ORDER BY valid_from;
-- Expect one large seeding date, then a few thousand versions/day
```

**Current status of every AI-authored note:**

```sql
SELECT s.current_status, COUNT(*) AS notes
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
  ON s.note_id = n.note_id AND n.is_current
WHERE n.creator_type = 'AI'
GROUP BY s.current_status;
```

**Ad-hoc peek at any historical raw snapshot (partition-pruned):**

```sql
SELECT * FROM `birdwatch2025.silver.notes_at`(DATE '2026-07-01') LIMIT 100;
```

---

## Historical Backfill

**Outcome.** The full replay finished on 2026-07-23. Gold covered data dates 2026-01-01 to 2026-07-20: 2.9M notes, 1.5M users, 182.9M `fact_ratings` rows and 458.8M status snapshots, with 0 duplicate current rows. Twenty-one data dates were skipped for missing or partial source files (see [Current Status](#current-status)). That warehouse was deleted on 2026-11-03. The steps below are the recipe for a rebuild. The pre-run checklist was all done in July: the loader ran in `northamerica-northeast1`, old-format `batSignals` went to `bronze.note_requests_legacy`, and Gold was truncated before the replay.

**Why order matters:** SCD2 history is built by diffing consecutive snapshots against warehouse state. Bronze loads are order-independent; Gold must be strictly chronological. Hence two phases:

```bash
# Phase A — Bronze, parallel, runs INSIDE GCP via the function (terabytes never touch your laptop)
gsutil ls gs://birdwatch_raw_data/ | ...build dates file...   # see infra script header
bash infra/backfill_bronze_via_function.sh dates.txt results.tsv 6

# Phase B — Gold, strictly serial, halts on first failure (never skip a date)
python backfill.py 2026-01-01 2026-07-06 --gold-only
```

**Before running a full backfill:**

1. **Co-locate the loader with the bucket.** Deploy a copy of the function in `northamerica-northeast1` — cross-region streaming measured ~6× slower during the July 2026 subset test and dominates wall-clock time.
2. **Decide on old-format `batSignals`.** January files use a per-request schema (`userId, tweetId, createdAtMillis, sourceLink`) instead of the current per-tweet one; the loader refuses them by design. Options: a second Bronze table, a mapping, or skipping the category for early dates.
3. **Truncate Gold first** (`dim_notes`, `dim_users`, all three facts, `pipeline_log`) — existing history starts at 2026-06-30 and must be rebuilt from January so version chains are complete.
4. **Run Phase B from an always-on machine, or drive it through the function** (`gold_only` per date, sequential). Laptop sleep froze one overnight attempt; `caffeinate` does not survive a closed lid.

Bronze partitions already banked (including partial January ones from earlier attempts) are reused automatically — resumed dates skip loaded shards.
