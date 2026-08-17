"""Append raw data to Bronze partitioned tables via BigQuery native GCS load jobs.

Using load_table_from_uri (GZIP TSV → BigQuery) instead of load_table_from_dataframe
avoids pandas/PyArrow serialization overhead and is 3-5× faster for large shards.
"""

from datetime import date

from google.cloud import bigquery, storage

from ingest import EXPECTED_HEADERS

PROJECT = "birdwatch2025"
BRONZE = f"{PROJECT}.bronze"
BUCKET_NAME = "birdwatch_raw_data"

BQ_CLIENT = bigquery.Client()
GCS_CLIENT = storage.Client()

CATEGORY_TO_TABLE = {
    "notes":             f"{BRONZE}.notes",
    "ratings":           f"{BRONZE}.ratings",
    "noteStatusHistory": f"{BRONZE}.note_status_history",
    "userEnrollment":    f"{BRONZE}.user_enrollment",
    "batSignals":        f"{BRONZE}.note_requests",
    "batSignals_legacy": f"{BRONZE}.note_requests_legacy",
}


def load_shard_to_bronze(
    category: str,
    gcs_uri: str,
    temp_blob_name: str,
    data_date: date,
    columns: list[str] | None = None,
) -> int:
    """Load a prepared GZIP TSV from GCS into the Bronze table via a native BQ load job.

    BigQuery parses and loads the file server-side — no pandas required.
    `columns` is the file's actual column list (older snapshots may carry a
    known subset of the current header — BigQuery appends by name and fills the
    absent destination columns with NULL). Defaults to the full current header.
    Deletes the temp GCS file after the load job completes.
    Returns the number of rows loaded.
    """
    table_id = CATEGORY_TO_TABLE[category]

    schema = (
        [bigquery.SchemaField(c, "STRING") for c in (columns or EXPECTED_HEADERS[category])]
        + [
            bigquery.SchemaField("_gcs_prefix",      "STRING"),
            bigquery.SchemaField("_data_date",        "DATE"),
            bigquery.SchemaField("_load_timestamp",   "TIMESTAMP"),
            bigquery.SchemaField("_source_filename",  "STRING"),
        ]
    )

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.CSV,
        field_delimiter="\t",
        # The source is raw unquoted TSV. Without this, BigQuery treats '"' as a
        # quote character and misparses any field that begins with a double quote.
        quote_character="",
        skip_leading_rows=1,
        write_disposition="WRITE_APPEND",
        schema=schema,
        autodetect=False,
        null_marker="",
    )

    job = BQ_CLIENT.load_table_from_uri(gcs_uri, table_id, job_config=job_config)
    job.result()

    # Clean up temp file (failed loads leave the file for debugging; a GCS
    # lifecycle rule on _temp/ removes leftovers after 1 day — see infra/)
    GCS_CLIENT.bucket(BUCKET_NAME).blob(temp_blob_name).delete()

    rows = job.output_rows
    print(f"  ✓ Loaded {rows:,} rows → {table_id} (partition {data_date})")
    return rows
