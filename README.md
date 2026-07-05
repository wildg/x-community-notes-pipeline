# X Community Notes Pipeline

An academic research data warehouse for [X (Twitter) Community Notes](https://communitynotes.x.com/) data. Pulls daily public snapshots from X's API, stages them in Google Cloud Storage, and loads them into a BigQuery medallion data warehouse (Bronze → Silver → Gold) with SCD Type 2 history for notes and contributors.

**GCP Project:** `birdwatch2025` | **Region:** `us-central1`

---

## Table of Contents

- [Architecture](#architecture)
- [Data Sources](#data-sources)
- [Database Schema (ERD)](#database-schema-erd)
- [Medallion Layers](#medallion-layers)
- [Services](#services)
- [Running the Pipeline](#running-the-pipeline)
- [Roadmap: Historical Backfill](#roadmap-historical-backfill)

---

## Architecture

```
X Community Notes API (public)
        │
        ▼
Cloud Scheduler (8 AM ET daily)
        │
        ▼
Cloud Function: download-birdwatch-daily
        │  Streams ZIPs directly to GCS
        ▼
GCS: gs://birdwatch_raw_data/
        │  {MMDD_download}-{MMDD_data}-{type}-{shard}.zip
        ▼
Cloud Function: load-birdwatch-to-bigquery
        │
        ├── BRONZE  birdwatch2025.bronze.*   (raw, append-only, partitioned by date)
        ├── SILVER  birdwatch2025.silver.*   (BigQuery views — cleaned, deduped, typed)
        └── GOLD    birdwatch2025.gold.*     (SCD2 dims + facts + BI views)
                │
                ▼
        Looker Studio Dashboard
```

---

## Data Sources

X publishes five TSV datasets daily at `https://ton.twimg.com/birdwatch-public-data/{YYYY}/{MM}/{DD}/`.

| File pattern | Rows represent | Shards |
|---|---|---|
| `notes-{N}.zip` | Individual community notes written on tweets | ~3 |
| `ratings-{N}.zip` | Ratings submitted by contributors on notes | ~7 |
| `noteStatusHistory-{N}.zip` | Scoring algorithm output snapshots per note | 1 |
| `userEnrollment-{N}.zip` | Contributor enrollment and scoring group state | 1 |
| `batSignals-{N}.zip` | Note requests (tweets flagged for note creation) | 1 |

**File naming convention:** `{MMDD_download}-{MMDD_data}-{type}-{shard:05d}.zip`
- Example: `0625-0622-ratings-00003.zip` = downloaded June 25, data dated June 22
- The data date is always the download date minus 3 days

---

## Database Schema (ERD)

```
gold.dim_date (static calendar)
        │
        │  rating_date_id
        ▼
gold.dim_users (SCD2) ──────────────────────────── gold.dim_notes (SCD2)
  user_sk (PK)                                        note_sk (PK)
  participant_id (NK)                                 note_id (NK)
  enrollment_state                                    author_participant_id → dim_users
  modeling_population                                 tweet_id
  modeling_group                                      classification
  number_of_times_earned_out                          summary
  valid_from / valid_to                               misleading_* flags (×7)
  is_current / is_deleted                             not_misleading_* flags (×5)
        │                                             trustworthy_sources
        │  rater_user_sk                              creator_type  ('AI'|'Human'|'Unknown')
        ▼                                             valid_from / valid_to
gold.fact_ratings ──────────────────────────────────►is_current / is_deleted
  rating_sk (PK)
  note_id → dim_notes
  rater_participant_id → dim_users
  rating_date_id → dim_date
  agree / disagree / helpful / not_helpful
  helpfulness_level
  helpful_* flags (×9)
  not_helpful_* flags (×11)

gold.fact_note_status_snapshots ─────────────────────►dim_notes
  status_snapshot_sk (PK)
  note_id → dim_notes
  note_author_participant_id → dim_users
  snapshot_date_id → dim_date
  current_status / current_core_status
  first_non_nmr_status / most_recent_non_nmr_status
  timestamp_minute_of_final_scoring_output  (dedup key)

gold.fact_note_requests
  tweet_id (PK, NK)
  note_request_feed_eligible_at
  api_{small,large,xl}_feed_eligible_at
  source_links / suggestions
```

**Key design decisions:**

- `creator_type` (`'AI'` | `'Human'` | `'Unknown'`) is derived from `enrollment_state = 'apiEarnedIn'` in `user_enrollment` and persisted directly on `dim_notes` at load time.
- `dim_notes` and `dim_users` use **SCD Type 2**: attribute changes create a new version row (`valid_from`/`valid_to`/`is_current`), and logical deletions set `is_deleted = TRUE`.
- Surrogate keys (`_sk`) are ETL-managed INT64 sequences (BigQuery has no native IDENTITY columns).

---

## Medallion Layers

### Bronze — `birdwatch2025.bronze`

Raw ingestion layer. Append-only; never truncated. Each daily pipeline run adds one `_data_date` partition per table. All source columns are stored as `STRING` exactly as they appear in the TSV files.

| Table | Source file |
|---|---|
| `bronze.notes` | `notes-*.zip` |
| `bronze.ratings` | `ratings-*.zip` |
| `bronze.note_status_history` | `noteStatusHistory-*.zip` |
| `bronze.user_enrollment` | `userEnrollment-*.zip` |
| `bronze.note_requests` | `batSignals-*.zip` |

Every row carries four ETL metadata columns: `_gcs_prefix`, `_data_date`, `_load_timestamp`, `_source_filename`.

DDL: `sql/01_bronze.sql`

### Silver — `birdwatch2025.silver`

Cleaning layer, implemented as **BigQuery views** (no data copy). Silver always reflects the latest `_data_date` partition in Bronze, automatically, with no ETL action required.

Each view applies:
- Deduplication (`ROW_NUMBER() OVER (PARTITION BY natural_key ORDER BY ...)`)
- Type casting (`CAST(... AS INT64)`, `TIMESTAMP_MILLIS(...)`)
- Column renaming to snake_case
- Derived fields (`creator_type`, NULL-safe epoch conversions for sentinel values like `timestampOfLastEarnOut = '1'`)

| View | Dedup key |
|---|---|
| `silver.notes` | `noteId` |
| `silver.ratings` | `(noteId, raterParticipantId)` |
| `silver.note_status_history` | `noteId` (latest `timestampMinuteOfFinalScoringOutput`) |
| `silver.user_enrollment` | `participantId` |
| `silver.note_requests` | `tweetId` |

DDL: `sql/02_silver.sql`

### Gold — `birdwatch2025.gold`

BI-ready layer. Updated daily by the load pipeline via BigQuery `MERGE` and `INSERT` statements reading from Silver views.

**Dimension tables (SCD2):**

| Table | Load pattern |
|---|---|
| `gold.dim_notes` | 3-step SCD2 MERGE (new + changed + deleted) |
| `gold.dim_users` | 3-step SCD2 MERGE |

**Fact tables:**

| Table | Load pattern | Dedup key |
|---|---|---|
| `gold.fact_ratings` | INSERT WHERE NOT EXISTS | `(note_id, rater_participant_id)` |
| `gold.fact_note_status_snapshots` | INSERT WHERE NOT EXISTS | `(note_id, timestamp_minute_of_final_scoring_output)` |
| `gold.fact_note_requests` | MERGE (upsert) | `tweet_id` |

**BI views (Looker Studio ready):**

| View | Description |
|---|---|
| `gold.v_current_note_status` | Latest scoring snapshot per note |
| `gold.v_weekly_note_counts` | Weekly note creation counts by `creator_type` |
| `gold.v_publication_funnel` | Written → rated → Currently Rated Helpful funnel |
| `gold.v_rater_lifecycle` | All SCD2 enrollment state changes per user |
| `gold.v_top_tweets_by_notes` | Tweets with the most community notes |
| `gold.v_contributor_score_panel` | Contributor scoring group panel over time |

DDL: `sql/03_gold_dimensions.sql`, `sql/04_gold_facts.sql`, `sql/05_gold_views.sql`

---

## Services

### `services/download-birdwatch-daily/`

Cloud Function that runs daily at 8 AM ET. Downloads all ZIP shards for each category from the X public data URL and streams them to `gs://birdwatch_raw_data/`.

| File | Purpose |
|---|---|
| `main.py` | Cloud Function entry point (`download_daily_snapshot`). Accepts `{"date": "YYYY-MM-DD"}` or defaults to today. 3 parallel download workers. |
| `requirements.txt` | `requests`, `google-cloud-storage`, `functions-framework` |
| `download-documentation.md` | Operations guide: deploy, trigger manually, monitor, update schedule |

### `services/load-birdwatch-to-bigquery/`

Cloud Function that runs daily at 9 AM ET (after download completes). Reads from GCS and loads all Bronze → Silver → Gold layers.

| File | Purpose |
|---|---|
| `main.py` | Cloud Function entry point (`load_birdwatch_to_bigquery`). Accepts `{"date": "YYYY-MM-DD"}` or defaults to latest GCS prefix. Orchestrates all pipeline steps and writes to `gold.pipeline_log`. |
| `ingest.py` | GCS prefix resolution, ZIP streaming, TSV header validation, shard concatenation |
| `bronze.py` | `WRITE_APPEND` to partitioned Bronze tables (never truncates) |
| `scd2.py` | 3-step SCD2 MERGE logic for `gold.dim_notes` and `gold.dim_users` |
| `load_facts.py` | INSERT (skip existing) for fact tables; MERGE for `fact_note_requests` |
| `backfill.py` | Phase 2 historical replay — see [Roadmap](#roadmap-historical-backfill) |
| `requirements.txt` | `functions-framework`, `google-cloud-bigquery`, `google-cloud-storage`, `pandas`, `pyarrow`, `db-dtypes` |
| `load-documentation.md` | Operations guide: first-time setup, deploy, trigger manually, monitor, backfill |

---

## Running the Pipeline

### First-time setup

```bash
# 1. Create BigQuery datasets
bq mk --dataset --location=us-central1 birdwatch2025:bronze
bq mk --dataset --location=us-central1 birdwatch2025:silver
bq mk --dataset --location=us-central1 birdwatch2025:gold

# 2. Create tables and views (run in order)
bq query --use_legacy_sql=false < sql/01_bronze.sql
bq query --use_legacy_sql=false < sql/02_silver.sql
bq query --use_legacy_sql=false < sql/03_gold_dimensions.sql
bq query --use_legacy_sql=false < sql/04_gold_facts.sql
bq query --use_legacy_sql=false < sql/05_gold_views.sql

# 3. Deploy Cloud Functions
cd services/download-birdwatch-daily
gcloud functions deploy download-birdwatch-daily \
    --gen2 --runtime=python311 --region=us-central1 \
    --source=. --entry-point=download_daily_snapshot \
    --trigger-http --timeout=720s --memory=512MB

cd ../load-birdwatch-to-bigquery
gcloud functions deploy load-birdwatch-to-bigquery \
    --gen2 --runtime=python311 --region=us-central1 \
    --source=. --entry-point=load_birdwatch_to_bigquery \
    --trigger-http --timeout=1800s --memory=2048MB
```

### Trigger a load manually

```bash
# Load latest available data
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json"

# Load a specific date (download date, not data date)
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-06-25"}'
```

### Monitor pipeline health

```sql
-- Recent runs
SELECT run_date, gcs_prefix, status, notes_rows, ratings_rows, error_message
FROM `birdwatch2025.gold.pipeline_log`
ORDER BY run_date DESC LIMIT 10;

-- Gold layer counts
SELECT COUNT(*) FROM `birdwatch2025.gold.dim_notes` WHERE is_current = TRUE;
SELECT COUNT(*) FROM `birdwatch2025.gold.fact_ratings`;
SELECT * FROM `birdwatch2025.gold.v_publication_funnel`;
```

---

## Roadmap: Historical Backfill

The GCS bucket contains daily snapshots going back to **January 1, 2026**. The pipeline currently loads only from the latest available date. The next phase replays all historical prefixes in chronological order to build accurate SCD2 history for `dim_notes` and `dim_users`.

**Why chronological order matters for SCD2:** Each day's run compares Silver (latest data) against Gold (yesterday's state) to detect changes. Running Jan 1 first means every record starts with `valid_from = 2026-01-01`; running Jan 2 then detects the first set of changes and creates version 2 rows with `valid_from = 2026-01-02`, and so on. Processing out of order would corrupt the `valid_from`/`valid_to` chains.

**Plan:**

1. Truncate all Gold dim and fact tables (the current data loaded for Phase 1 has `valid_from = 2026-06-xx` and would break the SCD2 chain if left in place).

   ```sql
   TRUNCATE TABLE `birdwatch2025.gold.dim_notes`;
   TRUNCATE TABLE `birdwatch2025.gold.dim_users`;
   TRUNCATE TABLE `birdwatch2025.gold.fact_ratings`;
   TRUNCATE TABLE `birdwatch2025.gold.fact_note_status_snapshots`;
   TRUNCATE TABLE `birdwatch2025.gold.fact_note_requests`;
   ```

2. Run the backfill script from the load service:

   ```bash
   cd services/load-birdwatch-to-bigquery

   # Dry run: list all GCS prefixes that would be processed
   python backfill.py --dry-run

   # Full backfill: Jan 1, 2026 → yesterday
   python backfill.py

   # Or a custom range
   python backfill.py 2026-01-01 2026-06-25
   ```

   The script iterates chronologically, skips dates with no GCS data, and continues past individual failures (logging them to `gold.pipeline_log`).

3. After backfill, check for gaps:

   ```sql
   SELECT run_date, status, error_message
   FROM `birdwatch2025.gold.pipeline_log`
   WHERE status = 'FAILED'
   ORDER BY run_date;
   ```

**Estimated scope:** ~177 daily prefixes (Jan 1 → Jun 26, 2026). Each run processes ~10 shards and runs 9 BigQuery DML statements. Expected wall time: 2–4 hours depending on data volume.
