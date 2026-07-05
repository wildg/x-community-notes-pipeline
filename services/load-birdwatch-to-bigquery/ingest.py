"""GCS prefix resolution, ZIP streaming, header validation, and shard preparation."""

import gzip
import io
import zipfile
from datetime import date, timedelta

import pandas as pd
from google.cloud import storage

BUCKET_NAME = "birdwatch_raw_data"
GCS_CLIENT = storage.Client()

# Canonical category names → bronze table names
CATEGORIES = {
    "notes":             "notes",
    "ratings":           "ratings",
    "noteStatusHistory": "note_status_history",
    "userEnrollment":    "user_enrollment",
    "batSignals":        "note_requests",
}

EXPECTED_HEADERS = {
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


def prefix_from_date(target_date: date) -> str:
    """Return the GCS blob prefix for a given download date.

    The download service names blobs as: {download_MMDD}-{data_MMDD}-
    where data_date = download_date - 3 days.
    """
    data_date = target_date - timedelta(days=3)
    return (
        f"{target_date.month:02d}{target_date.day:02d}-"
        f"{data_date.month:02d}{data_date.day:02d}-"
    )


def data_date_from_prefix(prefix: str) -> date:
    """Parse the data date from a GCS prefix string like '0625-0622-'."""
    parts = prefix.rstrip("-").split("-")
    # parts = ['0625', '0622']
    raw = parts[1]  # MMDD of data date
    month, day = int(raw[:2]), int(raw[2:])
    # Infer year: if MM-DD is in the future relative to today, it's the previous year
    today = date.today()
    candidate = date(today.year, month, day)
    if candidate > today:
        candidate = date(today.year - 1, month, day)
    return candidate


def get_latest_prefix() -> str:
    """Return the most recent GCS prefix available in the bucket."""
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    prefixes = set()
    for blob in bucket.list_blobs():
        parts = blob.name.split("-")
        if len(parts) >= 2 and len(parts[0]) == 4 and len(parts[1]) == 4:
            prefixes.add(f"{parts[0]}-{parts[1]}-")
    if not prefixes:
        raise RuntimeError(f"No blobs found in gs://{BUCKET_NAME}/")
    return sorted(prefixes)[-1]  # lexicographic sort is correct for MMDD


def list_blobs_for_prefix(prefix: str) -> dict[str, list[str]]:
    """Return {category_key: [blob_name, ...]} for all shards under a prefix."""
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    result: dict[str, list[str]] = {}
    for blob in sorted(bucket.list_blobs(prefix=prefix), key=lambda b: b.name):
        stem = blob.name.removeprefix(prefix).removesuffix(".zip")  # e.g. 'ratings-00003'
        cat = stem.rsplit("-", 1)[0]                                # e.g. 'ratings'
        result.setdefault(cat, []).append(blob.name)
    return result


def stream_tsv_from_gcs(blob_name: str) -> pd.DataFrame:
    """Download a single ZIP blob from GCS and return its TSV as a DataFrame (all str).

    Only use this for small files. For large shards use iter_tsv_chunks_from_gcs.
    """
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    blob = bucket.blob(blob_name)
    zip_bytes = blob.download_as_bytes()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        tsv_name = zf.namelist()[0]
        with zf.open(tsv_name) as f:
            return pd.read_csv(f, sep="\t", dtype=str, low_memory=False, keep_default_na=False)


def iter_tsv_chunks_from_gcs(blob_name: str, chunksize: int = 50_000):
    """Download a ZIP from GCS and yield the TSV as DataFrame chunks.

    Keeps only one chunk in memory at a time — safe for multi-GB TSV files.
    The compressed ZIP is held in memory (~10% of uncompressed size) while
    iterating; it is released when the generator is exhausted or closed.
    """
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    blob = bucket.blob(blob_name)
    zip_bytes = blob.download_as_bytes()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        tsv_name = zf.namelist()[0]
        with zf.open(tsv_name) as f:
            reader = pd.read_csv(
                f, sep="\t", dtype=str, low_memory=False,
                keep_default_na=False, chunksize=chunksize,
            )
            yield from reader


def validate_df(df: pd.DataFrame, category: str, blob_name: str) -> None:
    """Raise if headers mismatch or DataFrame is empty."""
    expected = EXPECTED_HEADERS.get(category)
    if expected is None:
        return  # unknown category; skip header check
    actual = list(df.columns)
    if actual != expected:
        raise ValueError(
            f"{blob_name}: header mismatch for category '{category}'.\n"
            f"  Expected: {expected}\n"
            f"  Got:      {actual}"
        )
    if len(df) == 0:
        raise ValueError(f"{blob_name}: empty after reading")


def prepare_shard_for_bq_load(
    blob_name: str,
    category: str,
    gcs_prefix: str,
    data_date: date,
    load_timestamp: str,
) -> tuple[str, str]:
    """Download a ZIP shard, validate its header, append metadata columns, and stream
    the result as a GZIP-compressed TSV directly to a temp GCS path.

    Memory-efficient design for shards up to 1.5 GB ZIP:
    - download_to_file() into BytesIO avoids the double-copy from download_as_bytes()
    - GzipFile streams into BlobWriter (8 MB upload chunks) instead of a full in-memory buffer
    - 64 MB read chunks + compresslevel=1 are ~20x faster than line-by-line at level 9

    Returns (gcs_uri, temp_blob_name). Caller must delete temp_blob_name after the
    BQ load job completes.
    """
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)

    meta_suffix = (
        f"\t{gcs_prefix}"
        f"\t{data_date.isoformat()}"
        f"\t{load_timestamp}"
        f"\t{blob_name}"
    ).encode("utf-8")
    meta_header = b"\t_gcs_prefix\t_data_date\t_load_timestamp\t_source_filename"

    # Download directly into BytesIO — avoids creating a separate bytes copy (~1.4 GB saved)
    print(f"    Downloading {blob_name}...")
    zip_io = io.BytesIO()
    bucket.blob(blob_name).download_to_file(zip_io)
    zip_io.seek(0)

    temp_blob_name = f"_temp/{blob_name.replace('.zip', '.tsv.gz')}"
    temp_blob = bucket.blob(temp_blob_name)
    temp_blob.content_type = "application/gzip"

    print(f"    Processing → streaming to {temp_blob_name}...")
    # Stream GZIP output directly to GCS in 8 MB upload chunks (never buffers full output)
    with temp_blob.open("wb", chunk_size=8 * 1024 * 1024) as gzip_dest:
        with zipfile.ZipFile(zip_io) as zf:
            tsv_name = zf.namelist()[0]
            with zf.open(tsv_name) as f, gzip.GzipFile(fileobj=gzip_dest, mode="wb", compresslevel=1) as gz:
                # Validate header (first line only)
                header_line = f.readline().rstrip(b"\r\n")
                actual_headers = header_line.decode("utf-8").split("\t")
                expected = EXPECTED_HEADERS.get(category)
                if expected and actual_headers != expected:
                    raise ValueError(
                        f"{blob_name}: header mismatch.\n"
                        f"  Expected: {expected}\n  Got:      {actual_headers}"
                    )
                gz.write(header_line + meta_header + b"\n")

                # Process data in 64 MB chunks — ~20x faster than line-by-line enumeration
                leftover = b""
                while True:
                    chunk = f.read(64 * 1024 * 1024)
                    if not chunk:
                        if leftover:
                            gz.write(leftover.rstrip(b"\r") + meta_suffix + b"\n")
                        break
                    data = leftover + chunk
                    lines = data.split(b"\n")
                    leftover = lines[-1]
                    for line in lines[:-1]:
                        stripped = line.rstrip(b"\r")
                        if stripped:
                            gz.write(stripped + meta_suffix + b"\n")

    zip_io.close()  # free the 1.4 GB ZIP buffer before BQ load job
    return f"gs://{BUCKET_NAME}/{temp_blob_name}", temp_blob_name


def load_category(category: str, blob_names: list[str]) -> pd.DataFrame:
    """Stream all shards for a category, validate each, and concatenate."""
    frames = []
    for blob_name in blob_names:
        df = stream_tsv_from_gcs(blob_name)
        validate_df(df, category, blob_name)
        frames.append(df)
    if not frames:
        raise RuntimeError(f"No shards found for category '{category}'")
    return pd.concat(frames, ignore_index=True)
