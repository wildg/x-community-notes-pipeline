# Code Review — X Community Notes Pipeline (`load-birdwatch-to-bigquery`)

**Reviewed:** `main.py`, `ingest.py`, `bronze.py`, `scd2.py`, `load_facts.py`, `backfill.py`, `sql/01_bronze.sql`, `sql/02_silver.sql`, `sql/03_gold_dimensions.sql`, `sql/04_gold_facts.sql`
**Date:** 2026-07-05

---

## 1. Overall Architecture Assessment

The overall design is sound and well thought out for a small research team. The medallion split is doing real work here:

- **Bronze as immutable, append-only, all-STRING** is exactly right for a source you don't control. When X changes something, you can always re-derive Silver/Gold from Bronze without re-downloading.
- **Per-shard idempotency** (`_get_loaded_shards` skipping shards already in the partition) is a genuinely good design — a timed-out run can be resumed safely, and BigQuery load jobs are atomic per file, so there's no partial-shard risk.
- **Native GCS → BigQuery load jobs** instead of pushing DataFrames through the client is the right call for this data volume — the heavy parsing happens server-side and is free.
- The Gold star schema (two SCD2 dimensions, three facts, BI views) matches what a Power BI semantic model wants.

There are two structural problems, both concentrated in the **Silver layer**:

1. **Silver views are anchored to `MAX(_data_date)`, not to the date being processed.** The Python pipeline carefully passes `reference_date=data_date` into every Gold step, but Silver ignores it and always shows the newest Bronze partition. This silently breaks the historical backfill (details in §4) and is the single most important issue in this review.
2. **Silver views don't get partition pruning.** `WHERE _data_date = (SELECT MAX(_data_date) ...)` is a dynamic filter — BigQuery cannot prune partitions with it, so every query against a Silver view scans the *entire* Bronze table, all partitions. With 6 months of full daily snapshots of ratings, that becomes very expensive very quickly (details in §4 and §7).

Also worth noting: the whole Gold layer (SCD2 + fact loads) is hand-rolled dynamic SQL in Python. It works, but this is exactly the shape of problem dbt was built for — `dbt snapshot` is SCD2 out of the box, incremental models replace the anti-joins, and column lists live in one place. Worth considering before the SQL grows further (§8).

**What's working well:** Bronze design and idempotency, native load jobs, sensible clustering/partitioning on the Gold tables, clear separation of concerns across modules, and good inline documentation.

---

## 2. SCD Type 2 Implementation Review

### 2.1 Is the 4-step pattern correct and complete?

The steps individually do what they say. But the pattern has **three logical gaps**:

**Gap A — Crash between "close" and "re-insert" permanently loses records (Critical).**
The four statements are separate jobs with no transaction around them. Consider this sequence:

1. Step 1 closes note 123 (`is_current = FALSE`, `valid_to = yesterday`).
2. The function crashes / times out before Step 3 runs.
3. The pipeline is **not** re-run for the same date; the next day's run happens instead.

On the next day, note 123 has no current row. Step 1's MERGE matches nothing (`is_current = TRUE` filter). Step 1b skips it (a row with that `note_id` exists in gold). Step 3 skips it too, because its guard is `closed.valid_to = DATE '{yesterday}'` — but "yesterday" has moved, and the stale row's `valid_to` no longer matches. **Note 123 never gets a current row again.**

Cloud Functions time out; with 8 × 1.4 GB ratings shards this is not a theoretical risk. Fix: wrap all four statements in one multi-statement transaction, submitted as a single script job:

```sql
BEGIN TRANSACTION;
  MERGE ...;   -- step 1
  INSERT ...;  -- step 1b
  UPDATE ...;  -- step 2
  INSERT ...;  -- step 3
COMMIT TRANSACTION;
```

BigQuery supports this natively, and it also removes the multi-scan cost of running four separate jobs against the same source.

**Gap B — Records that were deleted and later reappear are never re-inserted (High).**
Suppose a user disappears from `userEnrollment` (Step 2 marks them deleted), then reappears a month later. On the reappearance day:

- Step 1 MERGE: no match (no `is_current = TRUE` row).
- Step 1b: skipped — the `NOT EXISTS` checks for *any* row with that `participant_id`, and the deleted historical row exists.
- Step 3: skipped — the closed row's `valid_to` is a month old, not yesterday.

The record is silently frozen as deleted forever. Enrollment data churns like this in practice. Fix Step 1b's guard to check for a *current* row rather than any row, and let it also resurrect deleted keys:

```sql
-- Before (step 1b)
WHERE NOT EXISTS (
    SELECT 1 FROM gold.dim_users g WHERE g.participant_id = src.participant_id
)

-- After: insert when there is no CURRENT row and the key wasn't closed today
WHERE NOT EXISTS (
    SELECT 1 FROM gold.dim_users g
    WHERE g.participant_id = src.participant_id AND g.is_current = TRUE
)
AND NOT EXISTS (          -- leave same-day changes to step 3
    SELECT 1 FROM gold.dim_users c
    WHERE c.participant_id = src.participant_id AND c.valid_to = DATE '{yesterday}'
)
```

(With that change, Steps 1b and 3 could actually be merged into a single "insert a current row wherever one is missing" statement — simpler and it also self-heals Gap A.)

**Gap C — Step 3's filter can match rows closed by *previous* runs.**
`closed.valid_to = DATE '{yesterday}'` matches any row closed with that date, not specifically "rows closed by Step 1 of this run." In normal daily operation these coincide, and the `NOT EXISTS (... is_current = TRUE)` guard prevents duplicates, so this is benign — but it's fragile. It's the reason Gap A behaves the way it does. The "insert wherever a current row is missing" formulation above removes the coincidence entirely.

### 2.2 Duplicate `is_current = TRUE` rows?

Within a single clean run, no — the MERGE closes before the inserts, and both insert steps guard with `NOT EXISTS (... is_current = TRUE)`. Two *concurrent* runs (Cloud Scheduler retry firing while the first invocation is still alive, or an overlapping manual trigger) absolutely can produce duplicates, because the guard reads a snapshot from before the other run's insert commits. Protect against this at the orchestration level: set Cloud Scheduler retry count to 0 or make the function reject overlapping runs (e.g., a lock row in `pipeline_log`, or max-instances = 1 on the function).

### 2.3 Surrogate key generation: `MAX(sk) + ROW_NUMBER()`

- **Single sequential run:** safe. The scalar subquery is evaluated against a consistent snapshot, and Steps 1b and 3 run one after the other.
- **Sequential backfill:** safe for the same reason.
- **Concurrent runs:** unsafe. Two jobs both read `MAX(sk) = 1000` and both insert keys 1001..N — collisions with no error, because BigQuery doesn't enforce the `NOT NULL`/PK declaration.

Given that nothing here actually requires *sequential* integers, the simplest robust fix is to stop generating sequences:

```sql
-- Before
(SELECT IFNULL(MAX(note_sk), 0) FROM gold.dim_notes) + ROW_NUMBER() OVER (...)

-- After: deterministic, collision-free, order-independent
FARM_FINGERPRINT(CONCAT(CAST(src.note_id AS STRING), '|', CAST(DATE '{reference_date}' AS STRING)))
```

`FARM_FINGERPRINT(natural_key + valid_from)` is stable across reruns (a retried day regenerates the same key rather than a new one), which is a nice property for idempotency. Power BI does not care whether surrogate keys are dense.

### 2.4 Row hash: `|`-separated MD5 concat

Two real edge cases:

1. **Separator ambiguity.** `('a|', 'b')` and `('a', '|b')` concatenate to the same string, so a change between them is invisible — the record silently never gets a new version. `summary` is free text and can plausibly contain `|`.
2. **NULL vs empty string are identical.** `IFNULL(x, '')` makes a change from `NULL` to `''` undetectable. Minor, but it's a silent miss.

Both disappear with one change — hash a JSON-serialized struct instead of a hand-built concat:

```sql
-- Before
TO_HEX(MD5(CONCAT(IFNULL(CAST(classification AS STRING), ''), '|', ...)))

-- After: unambiguous field boundaries, distinguishes NULL from ''
TO_HEX(MD5(TO_JSON_STRING(STRUCT(classification, summary, believable, ...))))
```

This also kills the fragile `hash_expr.replace("creator_type", ...)` string surgery in `merge_dim_notes` — just put the full `IFNULL(u.creator_type, 'Unknown')` expression in the struct.

### 2.5 Deletion detection (Step 2)

The logic itself is correct, including the already-deleted case: rows marked deleted in a previous run have `is_current = FALSE`, so the `WHERE t.is_current = TRUE` filter never touches them again. Good. Two caveats:

- The reappearance case is broken downstream (Gap B above) — deletion works, un-deletion doesn't.
- Deletion detection is only as trustworthy as the source. If X ships a truncated `userEnrollment` file one day (it has happened with public data dumps), Step 2 will mass-"delete" thousands of users and Gap B means they won't come back cleanly. A cheap sanity guard helps: skip Step 2 (and alert) if the Silver row count dropped more than, say, 20% versus the previous run.

### 2.6 Walkthrough: author goes `Human` → `apiEarnedIn`

Day D, user U flips to `apiEarnedIn`; note N (authored by U) is otherwise unchanged:

1. **`merge_dim_notes` source subquery** joins `silver.notes` to `silver.user_enrollment` → `creator_type` for N is now `'AI'` → N's `row_hash` changes.
2. **Step 1** closes N's current row (`valid_to = D-1`).
3. **Step 3** inserts a new current row for N with `creator_type = 'AI'`, `valid_from = D`.
4. **`merge_dim_users`** independently versions U (`enrollment_state` is a tracked column).

Outcome: **correct** — both dimensions version properly, and history shows the note as Human-authored before D and AI-authored from D. Two caveats:

- Correct only because dims run in-order per day. Backfill out of order (or the Silver `MAX(_data_date)` issue in §4) breaks the historical accuracy of this exact scenario.
- If U drops out of the enrollment file entirely, the LEFT JOIN makes N's `creator_type` flip to `'Unknown'`, creating a new note version; if U reappears, it flips back — version churn in `dim_notes` driven purely by enrollment-file coverage, not by anything about the note. Consider deriving `creator_type` from the *last known* enrollment state (i.e., from `dim_users`' current row) rather than from the day's file only.

### 2.7 `valid_to = yesterday` vs `valid_to = reference_date`

Your convention is closed-closed inclusive: old row `[valid_from … D-1]`, new row `[D … NULL]`. That's internally consistent and fine for daily grain, **but it has one sharp edge**: if a record is created and changed on the same `reference_date` (e.g., a same-day rerun after upstream corrected data), Step 1 sets `valid_to = D-1` on a row whose `valid_from = D` — an impossible range (`valid_to < valid_from`) that breaks `BETWEEN` queries.

The standard warehouse convention is half-open: `valid_to = reference_date` (exclusive), point-in-time queries use `valid_from <= d AND (valid_to IS NULL OR valid_to > d)`. Zero-length same-day ranges become representable (`valid_from = valid_to`), and there are no `- 1` date gymnastics. I'd recommend switching, but do it before the backfill — it's painful to migrate after. If you keep closed-closed, at minimum make Step 1 set `valid_to = GREATEST(DATE '{yesterday}', target.valid_from)` and document the convention in the DDL.

---

## 3. BigQuery Load Mechanics Review

### 3.1 Memory footprint

The approach is *mostly* size-agnostic — output streaming is genuinely bounded (8 MB GCS chunks, gzip level 1) — but **input is not: the entire ZIP lives in a `BytesIO`**. Peak per shard:

| Component | Size |
|---|---|
| ZIP in `BytesIO` | ~1.4 GB (plus transient reallocation overhead as the buffer grows) |
| 64 MB read chunk + `leftover` + `data = leftover + chunk` copy | ~130–200 MB |
| gzip/upload buffers | tens of MB |

Per shard ≈ 1.6 GB; × 2 workers ≈ **3.2 GB**, plus the Python runtime, functions-framework, and both Google clients — call it 3.4–3.5 GB against a 4 GiB container. It works, but the headroom is one slightly-fat shard away from an OOM kill (and OOM kills are exactly the mid-run crashes that trigger SCD2 Gap A).

The fix is cheap because **GCS blob readers are seekable**, and `zipfile` only needs seek:

```python
# Before: whole ZIP in RAM
zip_io = io.BytesIO()
bucket.blob(blob_name).download_to_file(zip_io)
zip_io.seek(0)
with zipfile.ZipFile(zip_io) as zf:
    ...

# After: stream the ZIP directly from GCS — RAM per shard drops to ~100 MB
with bucket.blob(blob_name).open("rb", chunk_size=32 * 1024 * 1024) as zip_stream:
    with zipfile.ZipFile(zip_stream) as zf:
        ...
```

With that change you could raise `_MAX_SHARD_WORKERS` to 4 and cut wall-clock time, instead of being memory-bound at 2.

### 3.2 Chunked line-splitting edge cases

The mechanics are correct for well-formed TSV:

- **Chunk ends exactly on `\n`:** `split(b"\n")` yields a trailing `b""`, `leftover` becomes empty — handled.
- **Line spans chunks:** carried in `leftover` — handled.
- **No trailing newline on last line:** the `if leftover` flush handles it.
- **`\r\n`:** stripped. (A lone-`\r` line ending would break, but nothing emits those anymore.)
- One subtlety: `if stripped:` drops *empty* lines. A legitimate row whose fields are all empty would still contain tabs, so only truly zero-length lines are dropped — fine.

**A literal newline inside a field** would break the row in two: the fragment gets `meta_suffix` appended mid-record, and both halves have wrong column counts. With the schema fixed at N+4 columns, BigQuery rejects the load — a loud failure, which is acceptable. X's TSVs sanitize newlines out of `summary`, so in practice this doesn't fire.

**The bug that actually matters is quoting, and it's in `bronze.py`, not the splitter.** The load job uses `SourceFormat.CSV` with `field_delimiter="\t"` but never sets `quote_character`. BigQuery's default quote is `"` — so any field that *begins* with a double quote (extremely common in `summary`: `"Quote from the article…" is misleading`) triggers CSV quote parsing. BigQuery will swallow tabs — and with default settings potentially misalign every subsequent field — or fail with `Data between close quote and field separator`. Whether a given day loads cleanly depends on where quote characters happen to fall. The data is unquoted TSV, so say so:

```python
job_config = bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.CSV,
    field_delimiter="\t",
    quote_character="",        # ← ADD: data is raw TSV, never quoted
    skip_leading_rows=1,
    write_disposition="WRITE_APPEND",
    schema=schema,
    autodetect=False,
    null_marker="",
)
```

This is a one-line change and I'd rate it **Critical** — it can silently corrupt Bronze rows, and Bronze is your source of truth. Worth spot-checking already-loaded partitions for damage: `SELECT COUNT(*) FROM bronze.notes WHERE summary LIKE '"%'` compared against the raw file.

### 3.3 Partial temp-file writes

If an exception occurs inside the `with temp_blob.open("wb")` block, the `BlobWriter`'s close still *finalizes* the resumable upload — so yes, a truncated object can land in GCS. Two saving graces: (a) a truncated GZIP has no footer, so if it ever reached BigQuery the load job would fail loudly, not load partially; (b) in the current flow, the exception propagates before `load_shard_to_bronze` is ever called, so the bad temp file is never submitted. Net: no silent-corruption path, but orphaned garbage accumulates (next point). If you want to be strict, catch exceptions in `prepare_shard_for_bq_load` and delete the temp blob before re-raising.

### 3.4 Temp file accumulation

Cleanup only happens after a *successful* load (`bronze.py` deletes after `job.result()`). Any crash between temp write and load completion — and any failed load job — leaves a ~1 GB file in `_temp/` forever. Over months of daily runs plus a 180-day backfill, that's real storage money. No code needed — one bucket lifecycle rule:

```json
{"rule": [{"action": {"type": "Delete"},
           "condition": {"age": 1, "matchesPrefix": ["_temp/"]}}]}
```

### 3.5 `_get_loaded_shards`: injection and performance

- **Injection:** safe in practice — `data_date` is a Python `date` (parsed via `strptime`, so an attacker can't smuggle SQL through the HTTP `date` param), and `table_id` comes from an internal dict. But the f-string-into-SQL habit is what eventually bites; use a query parameter (`@data_date`) so the safety is structural, not incidental. Parameters also enable partition pruning, so there's no cost to doing it right.
- **Performance:** genuinely fine. The literal date predicate prunes to one partition, and BigQuery's columnar storage means only `_source_filename` bytes are read. Even on a billions-of-rows ratings table this stays cheap. One improvement: set `require_partition_filter = TRUE` on the Bronze tables so nobody (including future you) can accidentally run an unpruned query against them.

---

## 4. Silver Layer Design Review

### 4.1 Query cost: views over views over Bronze

Two compounding problems:

**Problem 1 — the `MAX(_data_date)` subquery defeats partition pruning.** BigQuery prunes partitions only for constant filter expressions (literals and query parameters). `WHERE _data_date = (SELECT MAX(_data_date) FROM …)` is dynamic, so **every query against a Silver view scans every partition of the underlying Bronze table**. You can verify this in one minute: dry-run `SELECT COUNT(*) FROM silver.ratings` and look at the bytes estimate — it will be the full table, not one day.

**Problem 2 — Gold reads Silver many times per run.** Per daily run: 4 SCD2 statements × (`silver.notes` + `silver.user_enrollment`) for dim_notes, 4 × `silver.user_enrollment` for dim_users, plus each fact load. Every one of those is a full Bronze scan.

Napkin math at month 6: Bronze ratings ≈ 180 partitions × (say) 250M rows ≈ 45B rows, order of **3–4 TB**. The `fact_ratings` load alone scans all of it daily → ~$20/day → **$600+/month for that one query**, growing linearly, before counting the SCD2 re-scans of `bronze.notes`. On-demand pricing will make this the dominant cost of the entire project, by far.

**The fix solves both this and the backfill bug:** materialize Silver per run, filtered by a *literal* date that Python already knows:

```python
def materialize_silver(data_date: date) -> None:
    BQ_CLIENT.query(f"""
        CREATE OR REPLACE TABLE `{PROJECT}.silver_wrk.notes` AS
        SELECT ...same transforms as the view...
        FROM `{PROJECT}.bronze.notes`
        WHERE _data_date = DATE '{data_date}'   -- literal → prunes to ONE partition
        QUALIFY ROW_NUMBER() OVER (PARTITION BY noteId ORDER BY ...) = 1
    """).result()
```

Then all Gold steps read the small materialized table (one snapshot, typed, deduped) as many times as they like — pruned once at materialization, and every downstream scan touches one day of data instead of the whole table. Keep the existing views for ad-hoc "show me the latest" exploration if you like, but the pipeline should not read them.

### 4.2 Backfill correctness — this is broken today

Per your stated procedure: the latest snapshot (say June 30) is loaded first, then the backfill replays from January 1 forward. Trace one backfill day:

1. `backfill.py` runs `run_pipeline(target_date=Jan 4)` → Bronze gets a `_data_date = Jan 1` partition. ✓
2. `merge_dim_notes(reference_date=Jan 1)` reads `silver.notes`.
3. `silver.notes` filters to `MAX(_data_date)` over all of Bronze — which is **June 30**, because the initial load already put it there.
4. SCD2 stamps June 30's data with `valid_from = Jan 1`.

Every replayed day re-processes the June 30 snapshot under a different date label. The result isn't "history with some gaps" — it's **no history at all**: `dim_notes` and `dim_users` will show today's attribute values back-dated across all of January–June, and since the June 30 data never changes day to day, most days produce no versions at all after the first. The SCD2 history the backfill exists to build is fiction. (Even without the initial latest-snapshot load, the design only works if dates are replayed strictly ascending with nothing newer ever present — one out-of-order run corrupts everything after it.)

The §4.1 materialization fix repairs this completely, because Silver becomes "the snapshot for the date being processed" rather than "whatever is newest." **Gold must then be rebuilt from scratch** (truncate dims/facts, re-run backfill) — anything already backfilled is wrong.

### 4.3 Dedup across shards of the same day

Correct. Shards are horizontal slices of one logical file, all landing in the same `_data_date` partition; `ROW_NUMBER() PARTITION BY noteId` operates across the whole partition, so a `noteId` appearing in two shards dedups to one row. One nit: when duplicates tie on `createdAtMillis` (they will — same record, same file), the surviving row is arbitrary and can differ between two executions of the same query. Harmless when duplicates are identical, confusing when they're not. Add a deterministic tie-breaker:

```sql
ROW_NUMBER() OVER (
    PARTITION BY noteId
    ORDER BY SAFE_CAST(createdAtMillis AS INT64) DESC,
             _source_filename DESC          -- ← deterministic tie-break
) AS rn
```

---

## 5. Data Quality & Schema Change Handling

### 5.1 Hard-fail on header mismatch

Failing hard is the **right default** — silently loading misaligned columns into Bronze would be far worse, and since BigQuery CSV loading maps by position, a reorder would scramble every column. Keep the fail. What's missing is graceful handling of the *most likely* change, which is X appending a new column:

- **Appended column** (most common): validate `actual[:len(expected)] == expected` instead of strict equality; log a warning listing the extras; optionally `ALTER TABLE ADD COLUMN` on Bronze and extend the load schema automatically. This turns "pipeline down until someone edits two Python files and a DDL" into "pipeline keeps running, warning tells you to formalize the column."
- **Renamed/removed/reordered** (rare, semantically dangerous): keep failing hard.
- Either way, the failure currently only surfaces if someone reads the logs or checks `pipeline_log`. Pair the hard fail with an actual alert (§6.6).

### 5.2 What slips through between Bronze and Silver

The transfer step validates the header and nothing else, which is the correct Bronze philosophy (land the truth, judge it later) — but Silver's `SAFE_CAST` then converts judgment into silent NULLs. Things that get through unnoticed:

- A numeric column full of garbage → 100% NULL in Silver, no error anywhere. Dashboards just quietly show blanks.
- Wrong-but-castable values (a timestamp where a count should be) → plausible wrong numbers.
- Note the inconsistency: `noteId`/`createdAtMillis`/`tweetId` use plain `CAST`, so one malformed ID makes *every Silver query fail at read time* — the error will appear to come from a random SCD2 step, nowhere near the bad data.

Recommendation: after each Bronze load, run one cheap DQ query per category on the new partition — count rows, count `SAFE_CAST` failures on key columns — write it to a `dq_log` table, and alert when failure rates cross a threshold. Ten lines of SQL buys you visibility into the whole "silent NULL" class.

### 5.3 INT64 overflow on tweet/note IDs

No practical risk. X Snowflake IDs are `(ms since 2010-11-04) << 22 | machine | sequence`; current values are ~1.9 × 10¹⁸ against an INT64 max of 9.22 × 10¹⁸. The timestamp field is 41 bits ≈ 69 years, so IDs stay within INT64 until roughly **2080** by design. Leave a comment in the DDL and move on.

### 5.4 The `summary` free-text field

- **Storage/query cost:** modest but real. Notes are only millions of rows, and BigQuery only reads columns you reference — but SCD2 versioning copies the full summary into every version, and the row-hash computation reads it every run. Fine to keep; just don't `SELECT *` in the BI views.
- **The actual risks are elsewhere:** it's the field most likely to contain `"` (the §3.2 quoting bug) and `|` (the §2.4 hash separator issue).
- **Power BI:** keep `summary` out of the semantic model's main tables (or in a detail table reached via drill-through). Wide text columns bloat the Vertipaq model and refresh times for no analytical value.

### 5.5 No freshness/monotonicity check

Two failure modes today:

1. **Regression:** someone (or a misconfigured scheduler) runs an *older* date after newer data is loaded. With current Silver, `MAX(_data_date)` masks it; after the §4.1 fix, Silver honestly reflects the old date — and SCD2 would happily "close" newer versions and write time-travel history. Worse than a crash.
2. **Staleness:** X stops publishing or the downloader breaks; `get_latest_prefix()` keeps returning the same old prefix, the pipeline keeps "succeeding," and nobody notices for weeks.

Both are one guard clause in `run_pipeline`:

```python
last = next(iter(BQ_CLIENT.query(
    "SELECT MAX(data_date) AS d FROM `birdwatch2025.gold.pipeline_log` WHERE status = 'SUCCESS'"
).result())).d
if last is not None and data_date <= last and not allow_backfill:
    raise RuntimeError(f"data_date {data_date} is not newer than last loaded {last}")
```

(`allow_backfill=True` passed only by `backfill.py`.) Pair with a staleness alert: if `MAX(data_date)` is more than ~4 days old, notify (§6.6).

### 5.6 Bonus: the MMDD prefix scheme is a time bomb

Not in your question list, but it's high-severity and sitting in `ingest.py`:

- **`get_latest_prefix()` breaks on January 1, 2027.** It sorts prefixes lexicographically by MMDD; the comment says "lexicographic sort is correct for MMDD" — true only within one calendar year. On Jan 1 the bucket contains `1231-…` (Dec 31) and `0101-…` (Jan 1); `sorted(...)[-1]` returns **December 31**. The pipeline will silently reload old data every day of the new year.
- **Prefix collisions after 12 months:** Jan 1 2026 and Jan 1 2027 produce identical blob names, so the downloader will overwrite last year's raw files.
- `data_date_from_prefix`'s year inference guesses wrong near year boundaries for the same reason.

Fix the naming at the source (`download-birdwatch-daily`): `{YYYYMMDD}-{YYYYMMDD}-{type}-{shard}.zip`, keep a fallback parser for the legacy names. Do this well before December.

---

## 6. Error Handling & Observability

### 6.1 The failure path in `run_pipeline`

Three holes:

1. **`log_pipeline_run` itself failing inside the `except` block.** `insert_rows_json` is a network call; if it throws, *its* exception propagates and the run dies having logged nothing. Wrap it:

   ```python
   except Exception as exc:
       error_msg = traceback.format_exc()
       print(f"\nPipeline FAILED:\n{error_msg}")
       try:
           log_pipeline_run(run_date, gcs_prefix, data_date, "FAILED", row_counts, str(exc), started_at)
       except Exception as log_exc:
           print(f"WARNING: failed to write pipeline_log: {log_exc}")
       raise
   ```

2. **Prefix resolution runs *before* the `try`.** If `get_latest_prefix()` or `list_blobs` throws there, no `pipeline_log` row is ever written — the run vanishes except for a Cloud Logging stack trace. Move the resolution inside the `try` (initialize `gcs_prefix = data_date = None` first so the except-side logging can't `NameError`).

3. **The successful-path `log_pipeline_run` (line 174) is inside the `try`.** If the pipeline fully succeeds but the log insert throws, the except block records the run as `FAILED` — after all data loaded correctly. Misleading forensics.

### 6.2 `print()` vs structured logging

Adequate to start — Cloud Functions gen2 routes stdout to Cloud Logging — but with two real costs: everything lands at `severity=DEFAULT` (so you can't build a log-based alert on "ERROR from this function" and multi-line tracebacks shatter into separate entries), and nothing is filterable by run. The 30-minute upgrade that captures most of the value: emit one JSON object per line (Cloud Logging parses it as structured automatically):

```python
import json, sys
def log(severity: str, message: str, **fields):
    print(json.dumps({"severity": severity, "message": message, **fields}), file=sys.stdout)

log("INFO", "shard loaded", category="ratings", shard=blob_name, rows=n, run_id=run_id)
```

Now `severity=ERROR` alerts work and every entry is queryable by `run_id`/`category`.

### 6.3 Streaming inserts for `pipeline_log`

Streaming (`insert_rows_json`) is the wrong tool for one row per day, for concrete reasons:

- **Streaming-buffer restrictions:** rows sit in the buffer for up to ~90 minutes, during which DML (UPDATE/DELETE) on them fails — annoying when you want to correct a bad log row.
- **No dedup as used:** retries at the HTTP layer can double-insert (you're not passing `row_ids`).
- **Recreate interaction:** after `CREATE OR REPLACE TABLE`, streaming inserts to the new incarnation can silently vanish for a few minutes — a classic trap during development, when this table gets recreated.

A plain parameterized `INSERT` DML statement has none of these problems and costs effectively nothing at this volume. Switch.

### 6.4 `run_id = None`

The comment ("BigQuery will assign via ROW_NUMBER in a scheduled query") describes machinery that doesn't exist — and a sequence is the wrong shape anyway. Generate the ID in Python at run start, change the column to STRING, and thread it through:

```python
import uuid
run_id = uuid.uuid4().hex   # at the top of run_pipeline
```

Then include it in the log row, in every structured log line (§6.2), and — via BigQuery job labels (`QueryJobConfig(labels={"run_id": run_id})`) — on every query job, so a run's cost and history are traceable end-to-end in `INFORMATION_SCHEMA.JOBS`.

### 6.5 Backfill continue-on-error

Wrong default *for this pipeline*, because SCD2 state is order-dependent. Two concrete harms:

- A failed date isn't just a gap: if it failed mid-Gold (after Step 1, before Step 3 — Gap A from §2.1), continuing to the next date **permanently corrupts** the affected records, unrecoverably without a Gold rebuild.
- Failures scroll past in a wall of output; there's no end-of-run failure list and no way to resume.

Default to halt-on-error with a couple of retries; make skipping explicit and record what was skipped:

```python
for attempt in range(3):
    try:
        run_pipeline(target_date=current)
        break
    except Exception as exc:
        print(f"  ✗ attempt {attempt+1} failed for {prefix}: {exc}")
else:
    failed.append(current)
    if not continue_on_error:
        sys.exit(f"Halting backfill at {current}; completed through {current - timedelta(days=1)}")
```

(Bronze's shard-skip idempotency makes same-date retries cheap — already-loaded shards are skipped.)

### 6.6 Monitoring gaps

For an unattended production pipeline feeding researchers, the missing pieces, in priority order:

1. **Failure alert** — Cloud Monitoring alert on function execution failures (or on a log-based metric for `severity=ERROR`), notifying email/Slack. Right now a run can fail for a week unnoticed unless someone queries `pipeline_log`.
2. **Freshness alert** — scheduled query: if `MAX(data_date) WHERE status='SUCCESS'` in `pipeline_log` is > 4 days old, alert. Catches the "downloader broke, loader idles happily" mode that failure alerts miss.
3. **Volume anomaly check** — today's row counts vs a trailing average (the data is in `pipeline_log` already); a 50% drop in ratings rows means a truncated source file.
4. **Cost guardrail** — until §4.1 is fixed this pipeline can burn serious money silently; set a BigQuery custom quota or at least a billing alert on the project.
5. **Timeout headroom** — the ratings phase (8 × 1.4 GB, 2 at a time) plus 8 Gold queries will flirt with Cloud Functions' 60-minute ceiling as data grows. Log per-phase elapsed times now so you see the wall coming; plan the move to Cloud Run Jobs (§8.4) before you hit it.

---

## 7. Performance & BigQuery Optimization

### 7.1 Repeated scans in SCD2

Fix in two layers, biggest first:

1. **Materialize Silver once per run** (§4.1). This is 95% of the win: the four SCD2 statements then re-scan a single-snapshot table (notes: a few GB) instead of the entire unpruned Bronze history each time.
2. **Then reduce statement count.** The source subquery (including the notes↔enrollment join and hashing) is currently evaluated in Steps 1, 1b, and 3. Stage it once:

   ```sql
   CREATE TEMP TABLE src AS SELECT ..., TO_HEX(MD5(TO_JSON_STRING(STRUCT(...)))) AS row_hash
   FROM silver_wrk.notes n LEFT JOIN silver_wrk.user_enrollment u ON ...;
   -- steps 1, 1b, 2, 3 all read FROM src
   ```

   inside the same script job as the `BEGIN TRANSACTION` fix from §2.1 — one job, one source evaluation, atomic. (The merged-1b/3 formulation from §2.1 also drops you from four statements to three.)

### 7.2 The `fact_ratings` anti-join

BigQuery executes `LEFT JOIN … WHERE IS NULL` as a hash anti-join — mechanically fine, but the sizing is the problem: the ratings file is *cumulative*, so this compares ~all ratings ever against ~all ratings ever, every day, to insert the ~0.5% that are new. Two fixes that compound:

1. **Pre-filter source by watermark.** Ratings are immutable and timestamped — don't offer 99.5% of the source to the join at all:

   ```sql
   FROM silver_wrk.ratings s
   WHERE s.created_at >= TIMESTAMP_SUB(
       (SELECT MAX(created_at) FROM gold.fact_ratings), INTERVAL 7 DAY)  -- overlap for late arrivals
   LEFT JOIN ... WHERE existing.note_id IS NULL
   ```

   The anti-join still guarantees exactness inside the overlap window; it just runs on ~7 days of rows instead of the full history.
2. **Constrain the probe side.** With the source filtered, also filter `existing` to the same window (`rating_date_id >= …`) so partition pruning shrinks the right side too. The existing `CLUSTER BY note_id, rater_participant_id` then helps within partitions.

Together: from "2 × full-table scan daily, growing forever" to a small bounded query.

### 7.3 `fact_note_status_snapshots` partitioning

`PARTITION BY snapshot_date_id CLUSTER BY note_id` is the right choice for this table. The team's likely queries:

- *"Current status of all notes"* → latest partition only — pruned, cheap. ✓
- *"Status of notes as of March 1"* → one partition. ✓
- *"Status trajectory of note X over time"* → all partitions, but `CLUSTER BY note_id` cuts each partition's scan to a sliver. ✓

Two refinements: (a) the grain key is `(note_id, timestamp_minute_of_final_scoring_output)` but `snapshot_date_id` is the *load* reference date — if X reruns scoring twice between snapshots you get two rows in one partition; that's fine, just make sure BI views say "as loaded on date D," not "scored on date D." (b) Ship a `v_note_status_current` view (latest partition) so Power BI never touches history by accident. Also note this table stores the full cumulative history file daily — it will quietly become your largest Gold table; consider inserting only rows whose scoring timestamp actually changed.

### 7.4 Pre-aggregation for Power BI

Yes, and this matters more than usual because the consumers are non-engineers who can't be expected to write pruned queries:

- **Summary tables via scheduled queries** (or just more steps in this pipeline — you already have an orchestrator): daily note counts by status/classification/creator_type, daily rating volumes, AI-vs-Human authorship trends. These are thousands of rows — Power BI refreshes in seconds and dashboard interactions cost nothing.
- **Materialized views** work for simple single-table aggregates (e.g., ratings counts by date) and self-refresh; their restrictions (limited joins, no window functions) rule them out for anything touching SCD2 dims — use summary tables there.
- **Power BI side:** use **Import mode** (or at minimum aggregation tables + composite model) rather than DirectQuery against the big facts. DirectQuery from non-technical users against an on-demand-billed warehouse is a cost incident waiting to happen — every slicer click is a billed query.

---

## 8. Maintainability & Scalability

### 8.1 Duplicated column lists

`EXPECTED_HEADERS` (ingest.py) and `CATEGORY_SOURCE_COLS` (bronze.py) are character-identical today, and nothing enforces that they stay so. Minimal fix — delete one:

```python
# bronze.py
from ingest import EXPECTED_HEADERS as CATEGORY_SOURCE_COLS
```

Better fix: one `schemas.py` describing each category once — source name, target name, type — from which the header list, the load schema, and ideally the Silver casting SQL are all derived:

```python
# schemas.py — single source of truth
NOTES = [
    Col("noteId",           "note_id",           "INT64"),
    Col("createdAtMillis",  "created_at_millis", "INT64", also_timestamp=True),
    Col("summary",          "summary",           "STRING"),
    ...
]
```

When X adds a column, one line changes and everything downstream follows. (The Silver views' 24 hand-written `SAFE_CAST` lines are itching to be generated from exactly this.)

### 8.2 f-string SQL

The recommended endpoint is **dbt**, and this project is squarely in its sweet spot: `dbt snapshot` *is* your SCD2 (replacing all of `scd2.py`, with the crash-window and reappearing-record gaps handled for you), incremental models replace the fact anti-joins, column lists live in one place, `dbt test` gives you the DQ checks from §5.2, and docs/lineage come free — valuable for the students who will inherit this. Keep Python for what it's good at (GCS mechanics, Bronze loads), call `dbt run` for Silver + Gold.

If dbt is too big a step right now, the incremental path: move SQL into `.sql` files under `sql/templates/` with named `{placeholders}`, load and `.format()` them in Python. You get syntax highlighting, reviewable diffs, and one date-formatting convention — at near-zero migration cost. Either way, stop growing the f-strings.

### 8.3 Parallelizing the backfill

The key insight: **the two phases have different ordering constraints.**

- **Bronze is embarrassingly parallel** — each date is an independent partition append, and per-shard idempotency already makes retries safe.
- **Gold SCD2 is inherently serial** — each day's versions depend on the previous day's state. Do not parallelize it; that's how duplicate current rows happen (§2.2).

So split the backfill:

```
Phase A (parallel): for all 180 dates → Bronze only.
    ThreadPool(4–6) locally, or fan out Cloud Function invocations with a bronze_only flag.
    Bound: GCS/network throughput. Est. hours, not days.

Phase B (serial): for each date ascending → Silver materialization + Gold.
    Pure BigQuery, no downloads. After the §4.1 fix, each iteration is a handful of
    pruned queries over one snapshot — a couple minutes per date. Est. a few hours total.
```

Requires one small refactor: `run_pipeline(bronze_only=True)` / `run_pipeline(gold_only=True)`. Also lets you re-run Gold history (e.g., after fixing SCD2 bugs) without ever re-downloading a byte — which, given §4.2, you are going to need.

### 8.4 2× shards / 10× volume

- **2× shards (~16 ratings shards):** works unchanged, but wall-clock doubles at `_MAX_SHARD_WORKERS = 2` and threatens the 60-min function ceiling. With the §3.1 streaming fix removing the memory bound, raise workers to 4–6 and it's a non-event.
- **10× volume:** three walls, in the order you'd hit them:
  1. **Cloud Functions runtime limits** (memory, 60-min timeout) → move the loader to **Cloud Run Jobs** (24 h timeout, up to 32 GB, same container, still Scheduler-triggered). This is the natural home for this workload anyway.
  2. **The Python re-gzip hop becomes the bottleneck** → eliminate it: have `download-birdwatch-daily` store `.tsv.gz` instead of ZIP, load straight to a temp table with a native job, add the metadata columns with one `INSERT … SELECT *, constants` — the loader stops touching data bytes entirely and becomes size-independent. (This also deletes the §3.2 line-splitting code and its edge cases.)
  3. **Unbounded scans dominate cost** → already fixed if §4.1/§7.2 are done; at 10× they're mandatory, not optimizations.
- The BigQuery side (partitioned loads, MERGE, pruned scans) scales to 10× without architectural change. Only the plumbing in front of it needs to evolve.

---

## 9. Summary & Priority Recommendations

| # | Severity | Issue | One-line fix |
|---|---|---|---|
| 1 | **Critical** | Silver `MAX(_data_date)` makes the backfill write fictional SCD2 history (§4.2) and defeats partition pruning — full Bronze scans on every query (§4.1) | Materialize Silver per run with a literal `WHERE _data_date = '{date}'`; rebuild Gold |
| 2 | **Critical** | BQ load default `quote_character='"'` can corrupt rows whose fields start with `"` (e.g. `summary`) (§3.2) | Add `quote_character=""` to `LoadJobConfig`; audit loaded partitions |
| 3 | **Critical** | Crash between SCD2 close and re-insert permanently strands records with no current row (§2.1-A) | Wrap the 4 steps in `BEGIN TRANSACTION … COMMIT` as one script job |
| 4 | **High** | Deleted-then-reappearing records are never re-inserted into dims (§2.1-B) | Change step 1b's guard to "no *current* row" instead of "no row at all" |
| 5 | **High** | MMDD prefixes: `get_latest_prefix()` returns Dec 31 data all of January 2027; blob names collide after 12 months (§5.6) | Switch downloader to `YYYYMMDD` naming before December |
| 6 | **High** | `fact_ratings` anti-join scans full cumulative source vs full fact daily (§7.2) | Watermark-filter source to a recent window before the anti-join |
| 7 | **High** | Concurrent runs (scheduler retry) can create duplicate `is_current` rows and colliding surrogate keys (§2.2, §2.3) | Max-instances = 1 / no scheduler retries; `FARM_FINGERPRINT(key, valid_from)` for SKs |
| 8 | **High** | Backfill continues past failures despite order-dependent SCD2 state (§6.5) | Halt-on-error with retries; report failed dates |
| 9 | **High** | No failure or freshness alerting — silent breakage for weeks (§6.6) | Cloud Monitoring alert on errors + staleness check on `pipeline_log` |
| 10 | Medium | `log_pipeline_run` can throw inside `except`, losing the failure record; pre-`try` errors never logged (§6.1) | try/except around the log call; move prefix resolution inside `try` |
| 11 | Medium | `\|`-separated row hash misses changes when values contain `\|`; NULL ≡ `''` (§2.4) | `MD5(TO_JSON_STRING(STRUCT(...)))` |
| 12 | Medium | `valid_to = yesterday` yields `valid_to < valid_from` on same-day create+change (§2.7) | Half-open intervals (`valid_to = reference_date`), before backfill |
| 13 | Medium | No freshness/monotonicity guard — replaying an old date rewrites history (§5.5) | Guard clause vs `MAX(data_date)` in `pipeline_log` |
| 14 | Medium | ~3.4 GB peak vs 4 GiB limit; OOM triggers issue #3 (§3.1) | Stream ZIP via `blob.open("rb")` — drops to ~100 MB/shard |
| 15 | Medium | Streaming inserts for `pipeline_log`: no dedup, 90-min DML lock, recreate trap (§6.3) | Plain `INSERT` DML |
| 16 | Medium | `SAFE_CAST` NULLs are invisible; plain `CAST` on IDs fails at read time far from the cause (§5.2) | Per-partition DQ query after each Bronze load |
| 17 | Medium | Column lists duplicated in `ingest.py` / `bronze.py` (§8.1) | Import one from the other; then a single `schemas.py` |
| 18 | Low | Orphaned `_temp/` files accumulate after crashes/failed loads (§3.4) | GCS lifecycle rule: delete `_temp/` after 1 day |
| 19 | Low | `run_id` always NULL; referenced mechanism doesn't exist (§6.4) | `uuid4().hex` in Python; STRING column; add to job labels |
| 20 | Low | `print()` logging: no severity, shattered tracebacks, nothing filterable (§6.2) | One-line JSON structured-log helper |
| 21 | Low | f-string SQL injection *pattern* (currently safe via `strptime`) (§3.5) | Query parameters throughout |
| 22 | Low | Silver dedup tie-break nondeterministic on equal timestamps (§4.3) | Add `_source_filename` to the `ORDER BY` |

### Top 3 recommendations

1. **Fix Silver, then rebuild Gold** (#1). Materialize Silver per run filtered by the literal `data_date` the pipeline already knows. This one change fixes the backfill's fictional history *and* eliminates the unpruned full-table scans that will otherwise dominate your GCP bill — correctness and cost in a single fix. Everything already backfilled through the current Silver views is wrong and must be rebuilt (cheap, once §8.3's bronze/gold split exists — no re-downloading).

2. **Make SCD2 atomic and closed under its edge cases** (#3, #4, #7). One script job with `BEGIN TRANSACTION`, the "insert wherever a current row is missing" guard, fingerprint surrogate keys, and no concurrent runs. Dimensions are the product here — the team's AI-vs-Human research question lives in `creator_type` version history, and these gaps corrupt it silently and unrecoverably.

3. **Add `quote_character=""` and defuse the two time bombs** (#2, #5). Three tiny changes — one line in `LoadJobConfig`, date-format fixes in the downloader and `get_latest_prefix` — that prevent silent Bronze corruption today and a guaranteed, hard-to-diagnose outage on January 1, 2027. Minutes of work; do them first because they're cheap, not because they're small.
