#!/bin/bash
# Phase B of the historical backfill: drive gold_only through the deployed
# Cloud Function, one download date at a time, STRICTLY in chronological order.
#
# SCD2 state is order-dependent: a date may only be applied after every earlier
# date has succeeded. On persistent failure this script HALTS (exit 1) rather
# than continuing past a gap. Re-running is safe: dates already recorded with
# HTTP 200 in the results log are skipped, and re-applying an already-applied
# date is a no-op (deterministic surrogate keys, hash-compared SCD2 merge,
# watermark-filtered facts).
#
# The function must be at --max-instances=1 --concurrency=1 while this runs
# (the SCD2 concurrent-run guard). A curl timeout on a still-running date is
# handled naturally: the retry gets 429 until the original finishes, then the
# idempotent re-run confirms it.
#
# Usage: backfill_gold_via_function.sh <dates_file> <results_log>

set -u
URL="${FUNCTION_URL:-https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery}"
DATES_FILE=$1
RESULTS=$2
MAX_ATTEMPTS=8

touch "$RESULTS"

get_token() {
  curl -sf -H "Metadata-Flavor: Google" \
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=${URL}" \
    2>/dev/null || gcloud auth print-identity-token 2>/dev/null
}

while IFS= read -r d; do
  [ -z "$d" ] && continue
  if grep -q "^${d}	200" "$RESULTS" 2>/dev/null; then
    echo "$(date -u +%H:%M:%S) $d already done — skipping"
    continue
  fi
  code=""
  for attempt in $(seq 1 $MAX_ATTEMPTS); do
    tok=$(get_token)
    resp=$(curl -sS -m 3500 -w $'\n%{http_code}' -X POST \
        -H "Authorization: bearer $tok" -H "Content-Type: application/json" \
        -d "{\"date\":\"$d\",\"gold_only\":true,\"allow_backfill\":true}" "$URL" 2>&1)
    code=$(printf '%s' "$resp" | tail -1)
    body=$(printf '%s' "$resp" | sed '$d' | tr '\n\t' '  ' | cut -c1-500)
    echo "$(date -u +%H:%M:%S) $d attempt $attempt -> HTTP $code"
    if [ "$code" = "200" ]; then break; fi
    if [ "$code" = "429" ]; then sleep 120; else sleep 60; fi
  done
  printf '%s\t%s\t%s\n' "$d" "$code" "$body" >> "$RESULTS"
  if [ "$code" != "200" ]; then
    echo "HALTED at $d after $MAX_ATTEMPTS attempts — SCD2 requires strict order."
    echo "Fix the issue, then re-run this script (completed dates are skipped)."
    exit 1
  fi
done < "$DATES_FILE"

echo "---"
echo "Gold phase complete: $(grep -c $'\t200\t' "$RESULTS" || true)/$(grep -vc '^$' "$DATES_FILE") dates succeeded."
