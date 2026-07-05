"""Append raw data to Bronze partitioned tables via BigQuery native GCS load jobs.

Using load_table_from_uri (GZIP TSV → BigQuery) instead of load_table_from_dataframe
avoids pandas/PyArrow serialization overhead and is 3-5× faster for large shards.
"""

from datetime import date

from google.cloud import bigquery, storage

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
}

# Source column names per category (must match EXPECTED_HEADERS in ingest.py)
CATEGORY_SOURCE_COLS: dict[str, list[str]] = {
    "notes": [
        "noteId", "noteAuthorParticipantId", "createdAtMillis", "tweetId", "classification",
        "believable", "harmful", "validationDifficulty", "misleadingOther", "misleadingFactualError",
        "misleadingManipulatedMedia", "misleadingOutdatedInformation", "misleadingMissingImportantContext",
        "misleadingUnverifiedClaimAsFact", "misleadingSatire", "notMisleadingOther",
        "notMisleadingFactuallyCorrect", "notMisleadingOutdatedButNotWhenWritten",
        "notMisleadingClearlySatire", "notMisleadingPersonalOpinion", "trustworthySources",
        "summary", "isMediaNote", "isCollaborativeNote",
    ],
    "ratings": [
        "noteId", "raterParticipantId", "createdAtMillis", "version", "agree", "disagree",
        "helpful", "notHelpful", "helpfulnessLevel", "helpfulOther", "helpfulInformative",
        "helpfulClear", "helpfulEmpathetic", "helpfulGoodSources", "helpfulUniqueContext",
        "helpfulAddressesClaim", "helpfulImportantContext", "helpfulUnbiasedLanguage",
        "notHelpfulOther", "notHelpfulIncorrect", "notHelpfulSourcesMissingOrUnreliable",
        "notHelpfulOpinionSpeculationOrBias", "notHelpfulMissingKeyPoints", "notHelpfulOutdated",
        "notHelpfulHardToUnderstand", "notHelpfulArgumentativeOrBiased", "notHelpfulOffTopic",
        "notHelpfulSpamHarassmentOrAbuse", "notHelpfulIrrelevantSources",
        "notHelpfulOpinionSpeculation", "notHelpfulNoteNotNeeded", "ratedOnTweetId",
        "ratingSourceBucketed", "suggestion", "suggestionId",
    ],
    "noteStatusHistory": [
        "noteId", "noteAuthorParticipantId", "createdAtMillis",
        "timestampMillisOfFirstNonNMRStatus", "firstNonNMRStatus",
        "timestampMillisOfCurrentStatus", "currentStatus",
        "timestampMillisOfLatestNonNMRStatus", "mostRecentNonNMRStatus",
        "timestampMillisOfStatusLock", "lockedStatus", "timestampMillisOfRetroLock",
        "currentCoreStatus", "currentExpansionStatus", "currentGroupStatus",
        "currentDecidedBy", "currentModelingGroup", "timestampMillisOfMostRecentStatusChange",
        "timestampMillisOfNmrDueToMinStableCrhTime", "currentMultiGroupStatus",
        "currentModelingMultiGroup", "timestampMinuteOfFinalScoringOutput",
        "timestampMillisOfFirstNmrDueToMinStableCrhTime",
    ],
    "userEnrollment": [
        "participantId", "enrollmentState", "successfulRatingNeededToEarnIn",
        "timestampOfLastStateChange", "timestampOfLastEarnOut", "modelingPopulation",
        "modelingGroup", "numberOfTimesEarnedOut",
    ],
    "batSignals": [
        "tweetId", "noteRequestFeedEligibleAtMillis", "apiSmallFeedEligibleAtMillis",
        "apiLargeFeedEligibleAtMillis", "apiXlFeedEligibleAtMillis", "sourceLinks", "suggestions",
    ],
}


def load_shard_to_bronze(
    category: str,
    gcs_uri: str,
    temp_blob_name: str,
    data_date: date,
) -> int:
    """Load a prepared GZIP TSV from GCS into the Bronze table via a native BQ load job.

    BigQuery parses and loads the file server-side — no pandas required.
    Deletes the temp GCS file after the load job completes.
    Returns the number of rows loaded.
    """
    table_id = CATEGORY_TO_TABLE[category]

    schema = (
        [bigquery.SchemaField(c, "STRING") for c in CATEGORY_SOURCE_COLS[category]]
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
        skip_leading_rows=1,
        write_disposition="WRITE_APPEND",
        schema=schema,
        autodetect=False,
        null_marker="",
    )

    job = BQ_CLIENT.load_table_from_uri(gcs_uri, table_id, job_config=job_config)
    job.result()

    # Clean up temp file
    GCS_CLIENT.bucket(BUCKET_NAME).blob(temp_blob_name).delete()

    rows = job.output_rows
    print(f"  ✓ Loaded {rows:,} rows → {table_id} (partition {data_date})")
    return rows
