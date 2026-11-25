# Birdwatch Automated Daily Download

## Overview

A Cloud Function downloads X Community Notes data daily at 8 AM ET, saving files to `gs://birdwatch_raw_data/` with the naming convention `MMDD-MMDD-{filename}.zip`.

## Architecture

```
Cloud Scheduler (8 AM ET daily)
       ↓
Cloud Function (download-birdwatch-daily)
       ↓
GCS Bucket (birdwatch_raw_data)
```

**Files downloaded per run (24 total):**
- `{prefix}notes-00000.zip`
- `{prefix}noteStatusHistory-00000.zip`
- `{prefix}userEnrollment-00000.zip`
- `{prefix}batSignals-00000.zip`
- `{prefix}ratings-00000.zip` through `{prefix}ratings-00019.zip`

**Naming convention:** `1204-1201-notes-00000.zip` = Dec 4 data, referencing Dec 1

**Daily flow:**
- Dec 8, 8 AM → downloads Dec 8 data
- Dec 9, 8 AM → downloads Dec 9 data

## Manual Operations

### Trigger a download manually

```bash
# Download today's data (default)
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/download-birdwatch-daily" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json"

# Download specific date
curl -X POST \
  "https://us-central1-birdwatch2025.cloudfunctions.net/download-birdwatch-daily" \
  -H "Authorization: bearer $(gcloud auth print-identity-token)" \
  -H "Content-Type: application/json" \
  -d '{"date": "2025-12-04"}'
```

### Force-run the scheduler

```bash
gcloud scheduler jobs run birdwatch-daily-download --location=us-central1
```

## Monitoring

### Check scheduler status

```bash
gcloud scheduler jobs describe birdwatch-daily-download --location=us-central1
```

Key fields:
- `state: ENABLED` — job is active
- `lastAttemptTime` — last execution time
- `scheduleTime` — next scheduled run
- `status.code` — 0 = success, non-zero = error

### View function logs

```bash
# Recent logs
gcloud functions logs read download-birdwatch-daily --region=us-central1 --gen2 --limit=50

# Logs from specific time
gcloud functions logs read download-birdwatch-daily --region=us-central1 --gen2 --start-time="2025-12-08T00:00:00Z"
```

### Verify files in GCS

```bash
gsutil ls gs://birdwatch_raw_data/1204-1201-*
```

## Updates

### Change schedule

```bash
# Change to 6 AM ET
gcloud scheduler jobs update http birdwatch-daily-download \
    --location=us-central1 \
    --schedule="0 6 * * *"
```

### Update function code

```bash
cd download_function
gcloud functions deploy download-birdwatch-daily \
    --gen2 \
    --runtime=python311 \
    --region=us-central1 \
    --source=. \
    --entry-point=download_daily_snapshot \
    --trigger-http \
    --timeout=720s \
    --memory=512MB
```

### Pause/resume scheduler

```bash
# Pause
gcloud scheduler jobs pause birdwatch-daily-download --location=us-central1

# Resume
gcloud scheduler jobs resume birdwatch-daily-download --location=us-central1
```

## Deletion

### Delete scheduler job

```bash
gcloud scheduler jobs delete birdwatch-daily-download --location=us-central1
```

### Delete function

```bash
gcloud functions delete download-birdwatch-daily --region=us-central1 --gen2
```

## Resources

| Resource | Location |
|----------|----------|
| Function | `us-central1/download-birdwatch-daily` |
| Scheduler | `us-central1/birdwatch-daily-download` |
| GCS Bucket | `gs://birdwatch_raw_data/` |
| Service Account | `<PROJECT_NUMBER>-compute@developer.gserviceaccount.com` |
| Console URL | [Cloud Functions](https://console.cloud.google.com/functions/details/us-central1/download-birdwatch-daily?project=birdwatch2025) |