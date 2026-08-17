"""Materialize per-run Silver work tables from Bronze.

The silver.* convenience views always show the latest Bronze partition and
cannot be partition-pruned (their MAX(_data_date) filter is dynamic), so the
pipeline never reads them. Instead it materializes silver.wrk_* tables for the
exact _data_date being processed, by calling the silver.*_at(DATE) table
functions (defined in sql/02_silver.sql) with a literal date — TVFs are inlined
by BigQuery, so the literal prunes the scan to a single Bronze partition.

This is also what makes the historical backfill correct: each replayed date's
Gold load reads that date's snapshot, not whatever partition happens to be
newest in Bronze.
"""

from datetime import date

from google.cloud import bigquery

PROJECT = "birdwatch2025"
BQ_CLIENT = bigquery.Client()

# Silver relation names: TVF is silver.<name>_at(DATE), work table is silver.wrk_<name>
SILVER_RELATIONS = [
    "notes",
    "ratings",
    "user_enrollment",
    "note_status_history",
    "note_requests",
]

# Relations whose snapshot may legitimately be empty. The per-tweet note
# requests feed launched 2026-01-07 with an empty file (earlier dates use the
# incompatible legacy format, which Bronze routes to note_requests_legacy), so
# an empty wrk_note_requests is expected for early data dates.
ALLOW_EMPTY = {"note_requests"}


def materialize_silver(data_date: date) -> None:
    """(Re)create silver.wrk_* tables for the given snapshot date.

    Raises if any work table comes out empty — an empty snapshot would look like
    a mass deletion to the SCD2 logic downstream.
    """
    for name in SILVER_RELATIONS:
        job = BQ_CLIENT.query(f"""
            CREATE OR REPLACE TABLE `{PROJECT}.silver.wrk_{name}` AS
            SELECT * FROM `{PROJECT}.silver.{name}_at`(DATE '{data_date}')
        """)
        job.result()

        count_row = next(iter(
            BQ_CLIENT.query(f"SELECT COUNT(*) AS n FROM `{PROJECT}.silver.wrk_{name}`").result()
        ))
        if count_row.n == 0:
            if name in ALLOW_EMPTY:
                print(f"  ⚠ silver.wrk_{name}: 0 rows (snapshot {data_date}) — allowed for this relation")
                continue
            raise RuntimeError(
                f"silver.wrk_{name} is empty for data_date {data_date} — "
                f"is the Bronze partition loaded?"
            )
        print(f"  ✓ silver.wrk_{name}: {count_row.n:,} rows (snapshot {data_date})")
