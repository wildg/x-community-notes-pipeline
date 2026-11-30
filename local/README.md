# Local rebuild (Phase 2)

Rebuilds Gold-shaped exports on a laptop from the raw daily ZIPs in `gs://birdwatch_raw_data`. It replaces BigQuery, whose datasets were deleted on 2026-11-03. DuckDB does the work. Nothing runs on GCP.

## Run it

```bash
.venv/bin/pip install -r local/requirements.txt     # duckdb, pyarrow, sqlglot

# 1. Download the prefixes you need into data/raw/<MMDD_download>-<MMDD_data>/
#    (data date = download date minus 3 days). Example for one day:
gcloud storage cp 'gs://birdwatch_raw_data/0716-0713-*' data/raw/0716-0713/
#    Optional: save blob MD5s so the manifest records them.
gcloud storage ls -L 'gs://birdwatch_raw_data/0716-0713-*' >> data/raw/blob_metadata.txt

# 2a. One week, Gold-shaped (needs the day before the window too)
.venv/bin/python local/build_week.py --start 2026-07-14 --end 2026-07-20

# 2b. Full note-text corpus from one snapshot (notes are cumulative back to 2021)
.venv/bin/python local/build_corpus.py --date 2026-11-04

# 3. Front-end data (after classification has labeled the corpus and the week)
.venv/bin/python local/build_dashboard_data.py
```

`data/raw/` and `exports/` are git-ignored.

## Files

| File | Role |
| --- | --- |
| `common.py` | Shared Bronze and Silver logic. Reads `EXPECTED_HEADERS` from the loader's `ingest.py` and the SCD2 tracked columns from `scd2.py` (with `ast`, so no Google imports). Transpiles the TVFs in `sql/02_silver.sql` from BigQuery to DuckDB with `sqlglot`. `materialize_silver()` is the local twin of the loader's `silver.py`. |
| `build_week.py` | Builds `exports/week_<start>_<end>/`: `notes`, `note_text`, `note_status`, `ratings`, `users_changed`, `users_cohort`, `note_requests` (all Parquet) and `manifest.json`. |
| `build_corpus.py` | Builds `exports/corpus_<date>/notes_corpus.parquet` and `manifest.json` for classification. |
| `build_dashboard_data.py` | Builds the front-end JSON in `front-end/public/data/` from the corpus, the week and their labels: `corpus_overview.json`, `corpus_language.json`, `week_topics.json` and `notes_recent/` (last `--recent-days`, default 30). Stops if any total disagrees with its source. See [`front-end/README.md`](../front-end/README.md#data-files). |
| `requirements.txt` | `duckdb`, `pyarrow`, `sqlglot`, pinned. |

## Rules it keeps from the loader

- Raw TSV is unquoted. Empty string means NULL.
- A line whose tab count differs from the header is dropped. More than 0.5% bad lines fails the shard.
- A header that is a prefix of `EXPECTED_HEADERS` is padded with NULLs.
- **One difference:** new trailing columns are accepted and kept unused. X added `timestampMillisAbovePcrhThreshold` to `noteStatusHistory` after July 2026. The loader's `ingest.py` would reject it.

## Outputs on disk (2026-11-24)

| Folder | Contents |
| --- | --- |
| `exports/week_2026-07-14_2026-07-20/` | The week export, plus language and topic labels from `classification/`. `week_..._for_tala.zip` is a zipped copy shared with Tala (agent and app deliverables). |
| `exports/corpus_2026-11-04/` | 3,288,947 notes (3,008,441 distinct texts, created 2021-01-28 to 2026-11-05), plus corpus language labels and their fresh review. |

Label files join on (`note_id`, `summary_md5`), never on `note_id` alone. A note's text can change between versions.
