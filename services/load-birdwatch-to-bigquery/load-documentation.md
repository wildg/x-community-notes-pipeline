# Birdwatch BigQuery Load Pipeline

> **Status (2026-11-24):** this function is not deployed (found deleted 2026-09-27), and its BigQuery datasets were deleted on 2026-11-03. This page describes the early design. For the final Phase 1 design see the root `README.md` and `CLAUDE.md`. Before redeploying, add `timestampMillisAbovePcrhThreshold` to the `noteStatusHistory` entry in `EXPECTED_HEADERS` in `ingest.py`, or every current file will fail the header check.

## Overview

A Cloud Function loads X Community Notes data from GCS into the BigQuery medallion data warehouse (Bronze → Silver → Gold) daily. It is intended to run after `download-birdwatch-daily` completes.

## Architecture

```
Cloud Scheduler (9 AM ET daily)       ← 1 hour after download-birdwatch-daily
       ↓
Cloud Function (load-birdwatch-to-bigquery)
       ↓
BigQuery birdwatch2025
   ├── bronze.*    (raw append-only, partitioned by _data_date)
   ├── silver.*    (cleaned BigQuery views — auto-reflect new bronze data)
   └── gold.*      (SCD2 dims + facts + BI views)
```

**Pipeline steps per run:**
1. Resolve GCS prefix for the target date (default: latest available)
2. Stream ZIP files from `gs://birdwatch_raw_data/`, unzip in memory, validate headers
3. Append all shards to `bronze.*` tables (WRITE_APPEND — never truncates)
4. Silver views auto-reflect new bronze partition (no action)
5. SCD2 MERGE → `gold.dim_notes`
6. SCD2 MERGE → `gold.dim_users`
7. INSERT new rows → `gold.fact_ratings`
8. INSERT new rows → `gold.fact_note_status_snapshots`
9. MERGE (upsert on tweet_id) → `gold.fact_note_requests`
10. Write entry to `gold.pipeline_log`

## First-Time Setup

### 1. Create BigQuery datasets

```bash
bq mk --dataset --location=us-central1 birdwatch2025:bronze
bq mk --dataset --location=us-central1 birdwatch2025:silver
bq mk --dataset --location=us-central1 birdwatch2025:gold
```

### 2. Run DDL scripts

```bash
# From the repo root
bq query --use_legacy_sql=false < sql/01_bronze.sql
bq query --use_legacy_sql=false < sql/02_silver.sql
bq query --use_legacy_sql=false < sql/03_gold_dimensions.sql
bq query --use_legacy_sql=false < sql/04_gold_facts.sql
bq query --use_legacy_sql=false < sql/05_gold_views.sql
```

### 3. Deploy the Cloud Function

```bash
cd services/load-birdwatch-to-bigquery
gcloud functions deploy load-birdwatch-to-bigquery \
    --gen2 \
    --runtime=python311 \
    --region=us-central1 \
    --source=. \
    --entry-point=load_birdwatch_to_bigquery \
    --trigger-http \
    --timeout=1800s \
    --memory=2048MB \
    --project=birdwatch2025
```

### 4. Create Cloud Scheduler job

```bash
gcloud scheduler jobs create http birdwatch-daily-load \
    --location=us-central1 \
    --schedule="0 14 * * *" \
    --uri="https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
    --http-method=POST \
    --oidc-service-account-email=<PROJECT_NUMBER>-compute@developer.gserviceaccount.com \
    --time-zone="America/New_York"
```

## Manual Operations

### Trigger a load manually

```bash
# Load latest available GCS data (default)
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json"

# Load a specific download date
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json" \
  -d '{"date": "2026-06-25"}'
```

The `date` parameter is the **download date** (i.e., the date the `download-birdwatch-daily` function ran). The corresponding data date is always 3 days earlier.

### Force-run the scheduler

```bash
gcloud scheduler jobs run birdwatch-daily-load --location=us-central1
```

### Run historical backfill (Phase 2)

```bash
cd services/load-birdwatch-to-bigquery

# Dry run: list all GCS prefixes that would be processed
python backfill.py --dry-run

# Backfill from Jan 1, 2026 → yesterday
python backfill.py

# Custom date range
python backfill.py 2026-03-01 2026-06-24

# After backfill, check pipeline_log for any FAILED dates
bq query --use_legacy_sql=false \
  "SELECT run_date, gcs_prefix, status, error_message
   FROM \`birdwatch2025.gold.pipeline_log\`
   WHERE status = 'FAILED'
   ORDER BY run_date"
```

**Note:** The backfill rebuilds SCD2 history chronologically. Run `backfill.py` only after clearing the gold dim tables, or the SCD2 chains will be incorrect (gold already has Phase 1 records with `valid_from = today`).

To rebuild gold dims from scratch before backfilling:

```sql
TRUNCATE TABLE `birdwatch2025.gold.dim_notes`;
TRUNCATE TABLE `birdwatch2025.gold.dim_users`;
TRUNCATE TABLE `birdwatch2025.gold.fact_ratings`;
TRUNCATE TABLE `birdwatch2025.gold.fact_note_status_snapshots`;
TRUNCATE TABLE `birdwatch2025.gold.fact_note_requests`;
```

## Monitoring

### Check pipeline_log

```sql
-- Recent runs
SELECT run_date, gcs_prefix, data_date, status,
       notes_rows, ratings_rows, users_rows, error_message,
       started_at, completed_at
FROM `birdwatch2025.gold.pipeline_log`
ORDER BY run_date DESC
LIMIT 10;

-- Failed runs
SELECT * FROM `birdwatch2025.gold.pipeline_log`
WHERE status = 'FAILED'
ORDER BY run_date DESC;
```

### Check scheduler status

```bash
gcloud scheduler jobs describe birdwatch-daily-load --location=us-central1
```

Key fields: `state: ENABLED`, `lastAttemptTime`, `status.code` (0 = success).

### View function logs

```bash
# Recent logs
gcloud functions logs read load-birdwatch-to-bigquery --region=us-central1 --gen2 --limit=100

# Logs for a specific time window
gcloud functions logs read load-birdwatch-to-bigquery \
    --region=us-central1 --gen2 \
    --start-time="2026-06-25T00:00:00Z"
```

### Verify BigQuery row counts

```sql
-- Bronze: confirm today's partition landed
SELECT _data_date, COUNT(*) AS rows
FROM `birdwatch2025.bronze.notes`
GROUP BY 1 ORDER BY 1 DESC LIMIT 5;

-- Silver: confirm latest data is visible (views auto-refresh)
SELECT COUNT(*) FROM `birdwatch2025.silver.notes`;
SELECT COUNT(*) FROM `birdwatch2025.silver.ratings`;

-- Gold: current dim counts
SELECT COUNT(*) AS current_notes FROM `birdwatch2025.gold.dim_notes` WHERE is_current = TRUE;
SELECT COUNT(*) AS current_users FROM `birdwatch2025.gold.dim_users` WHERE is_current = TRUE;
SELECT COUNT(*) AS total_ratings FROM `birdwatch2025.gold.fact_ratings`;

-- Spot-check creator_type distribution
SELECT creator_type, COUNT(*) FROM `birdwatch2025.gold.dim_notes`
WHERE is_current = TRUE GROUP BY 1;
```

## Updates

### Update function code

```bash
cd services/load-birdwatch-to-bigquery
gcloud functions deploy load-birdwatch-to-bigquery \
    --gen2 \
    --runtime=python311 \
    --region=us-central1 \
    --source=. \
    --entry-point=load_birdwatch_to_bigquery \
    --timeout=1800s \
    --memory=2048MB
```

### Change schedule

```bash
# Change to 10 AM ET
gcloud scheduler jobs update http birdwatch-daily-load \
    --location=us-central1 \
    --schedule="0 10 * * *"
```

### Pause/resume scheduler

```bash
gcloud scheduler jobs pause birdwatch-daily-load --location=us-central1
gcloud scheduler jobs resume birdwatch-daily-load --location=us-central1
```

## Deletion

```bash
gcloud scheduler jobs delete birdwatch-daily-load --location=us-central1
gcloud functions delete load-birdwatch-to-bigquery --region=us-central1 --gen2
```

## Resources

| Resource | Value |
|---|---|
| Function | `us-central1/load-birdwatch-to-bigquery` |
| Scheduler | `us-central1/birdwatch-daily-load` |
| GCS Bucket (source) | `gs://birdwatch_raw_data/` |
| BigQuery project | `birdwatch2025` |
| Bronze dataset | `birdwatch2025.bronze` |
| Silver dataset | `birdwatch2025.silver` |
| Gold dataset | `birdwatch2025.gold` |
| Service Account | `<PROJECT_NUMBER>-compute@developer.gserviceaccount.com` |
| Region | `us-central1` |
