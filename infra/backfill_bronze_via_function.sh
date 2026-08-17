#!/bin/bash
# Drive the bronze-only backfill through the deployed Cloud Function so the
# shard data stays inside GCP (running backfill.py --bronze-only locally would
# stream ~2 TB through this machine).
#
# Bronze loads are order-independent and per-shard idempotent, so dates run in
# parallel and the script can be re-run safely: dates already recorded with
# HTTP 200 in the results log are skipped.
#
# Usage: backfill_bronze_via_function.sh <dates_file> <results_log> [parallel=3]

set -u
# Override with FUNCTION_URL to target the co-located northamerica-northeast1
# deployment. On GCE the identity token comes from the metadata server (audience
# must match the URL, so prefer the run.app URL there).
URL="${FUNCTION_URL:-https://us-central1-birdwatch2025.cloudfunctions.net/load-birdwatch-to-bigquery}"
DATES_FILE=$1
RESULTS=$2
PAR=${3:-3}

get_token() {
  curl -sf -H "Metadata-Flavor: Google" \
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=${URL}" \
    2>/dev/null || gcloud auth print-identity-token 2>/dev/null
}

touch "$RESULTS"

run_one() {
  local d=$1
  if grep -q "^${d}	200" "$RESULTS" 2>/dev/null; then
    echo "$(date -u +%H:%M:%S) $d already done — skipping"
    return 0
  fi
  # Retry per date: shard loading is idempotent, so a timed-out or interrupted
  # call resumes where it left off (already-loaded shards are skipped).
  # 429 means all instances are busy — wait patiently rather than giving up.
  local attempt tok resp code body
  for attempt in $(seq 1 20); do
    tok=$(get_token)
    resp=$(curl -sS -m 3500 -w $'\n%{http_code}' -X POST \
        -H "Authorization: bearer $tok" -H "Content-Type: application/json" \
        -d "{\"date\":\"$d\",\"bronze_only\":true,\"allow_backfill\":true}" "$URL" 2>&1)
    code=$(printf '%s' "$resp" | tail -1)
    body=$(printf '%s' "$resp" | sed '$d' | tr '\n\t' '  ' | cut -c1-500)
    echo "$(date -u +%H:%M:%S) $d attempt $attempt -> HTTP $code"
    if [ "$code" = "200" ]; then break; fi
    if [ "$code" = "429" ]; then sleep 120; else sleep 30; fi
  done
  printf '%s\t%s\t%s\n' "$d" "$code" "$body" >> "$RESULTS"
}
export -f run_one get_token
export URL RESULTS

<"$DATES_FILE" xargs -n1 -P"$PAR" bash -c 'run_one "$@"' _

echo "---"
ok=$(grep -c $'\t200\t' "$RESULTS" || true)
total=$(wc -l < "$DATES_FILE" | tr -d ' ')
echo "Done: $ok/$total dates succeeded."
grep -v $'\t200\t' "$RESULTS" | sort -u | head -20 || true
