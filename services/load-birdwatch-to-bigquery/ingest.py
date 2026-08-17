"""GCS prefix resolution, ZIP streaming, header validation, and shard preparation."""

import gzip
import uuid
import zipfile
from datetime import date, datetime, timedelta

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

# Single source of truth for source column names/order per category.
# bronze.py builds the BigQuery load schema from this same list.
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
    # Old batSignals format (data dates <= 2026-01-06): one row per user note
    # request. Different grain than the current per-tweet format, so it loads
    # into its own Bronze table and never feeds Silver/Gold.
    "batSignals_legacy": [
        "userId", "tweetId", "createdAtMillis", "sourceLink",
    ],
}

# category → the legacy pseudo-category to route to when a shard's header
# matches the legacy format exactly (see prepare_shard_for_bq_load).
LEGACY_CATEGORY = {
    "batSignals": "batSignals_legacy",
}


def prefix_from_date(target_date: date) -> str:
    """Return the current-format GCS blob prefix for a given download date.

    Format: {YYYYMMDD download}-{YYYYMMDD data}- where data_date = download - 3 days.
    The year is included so prefixes never collide across years and always sort
    correctly at year boundaries (the legacy MMDD format did neither).
    """
    data_date = target_date - timedelta(days=3)
    return f"{target_date:%Y%m%d}-{data_date:%Y%m%d}-"


def legacy_prefix_from_date(target_date: date) -> str:
    """Return the legacy MMDD-MMDD- prefix used by blobs downloaded before the
    YYYYMMDD naming switch (all 2026 backfill data)."""
    data_date = target_date - timedelta(days=3)
    return f"{target_date:%m%d}-{data_date:%m%d}-"


def resolve_prefix_for_date(target_date: date) -> str | None:
    """Return the prefix (current or legacy format) that actually has blobs in
    GCS for the given download date, or None if neither exists."""
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    for prefix in (prefix_from_date(target_date), legacy_prefix_from_date(target_date)):
        if next(iter(bucket.list_blobs(prefix=prefix, max_results=1)), None) is not None:
            return prefix
    return None


def _date_from_raw(raw: str) -> date:
    """Parse a YYYYMMDD or legacy MMDD blob-name date segment into a date."""
    if len(raw) == 8:
        return datetime.strptime(raw, "%Y%m%d").date()
    # Legacy MMDD: if the month/day is in the future relative to today, it's last year
    month, day = int(raw[:2]), int(raw[2:])
    today = date.today()
    candidate = date(today.year, month, day)
    if candidate > today:
        candidate = date(today.year - 1, month, day)
    return candidate


def data_date_from_prefix(prefix: str) -> date:
    """Parse the data date from a GCS prefix like '20260625-20260622-' or legacy '0625-0622-'."""
    return _date_from_raw(prefix.rstrip("-").split("-")[1])


def download_date_from_prefix(prefix: str) -> date:
    """Parse the download date from a GCS prefix (current or legacy format)."""
    return _date_from_raw(prefix.split("-")[0])


def get_latest_prefix() -> str:
    """Return the GCS prefix with the most recent download date.

    Handles both current (YYYYMMDD-YYYYMMDD-) and legacy (MMDD-MMDD-) blob names.
    Prefixes are compared as real dates, not lexicographically — MMDD string
    sorting would return December 31 for the entire month of January.
    """
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    prefixes = set()
    for blob in bucket.list_blobs():
        parts = blob.name.split("-")
        if (
            len(parts) >= 2
            and len(parts[0]) in (4, 8) and parts[0].isdigit()
            and len(parts[1]) in (4, 8) and parts[1].isdigit()
        ):
            prefixes.add(f"{parts[0]}-{parts[1]}-")
    if not prefixes:
        raise RuntimeError(f"No blobs found in gs://{BUCKET_NAME}/")
    return max(prefixes, key=download_date_from_prefix)


def list_blobs_for_prefix(prefix: str) -> dict[str, list[str]]:
    """Return {category_key: [blob_name, ...]} for all shards under a prefix."""
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)
    result: dict[str, list[str]] = {}
    for blob in sorted(bucket.list_blobs(prefix=prefix), key=lambda b: b.name):
        stem = blob.name.removeprefix(prefix).removesuffix(".zip")  # e.g. 'ratings-00003'
        cat = stem.rsplit("-", 1)[0]                                # e.g. 'ratings'
        result.setdefault(cat, []).append(blob.name)
    return result


def prepare_shard_for_bq_load(
    blob_name: str,
    category: str,
    gcs_prefix: str,
    data_date: date,
    load_timestamp: str,
) -> tuple[str, str]:
    """Read a ZIP shard as a stream from GCS, validate its header, append metadata
    columns, and stream the result as a GZIP-compressed TSV to a temp GCS path.

    Size-agnostic design:
    - the ZIP is read through a seekable GCS BlobReader — it is never held fully
      in memory (peak RAM per shard is ~100 MB regardless of shard size)
    - GzipFile streams into BlobWriter (8 MB upload chunks) instead of a full in-memory buffer
    - 64 MB read chunks + compresslevel=1 are ~20x faster than line-by-line at level 9

    If anything fails mid-write, the (possibly truncated) temp object is deleted
    before re-raising so a partial GZIP can never reach a BigQuery load job.

    Returns (gcs_uri, temp_blob_name, effective_category, columns).
    effective_category is normally `category`, but switches to the legacy
    pseudo-category when the shard's header matches a known old format (routed
    to a separate Bronze table). `columns` is the column list the temp file was
    written with — the BQ load schema must be built from it (older snapshots may
    carry a subset of the current columns). Caller must delete temp_blob_name
    after the BQ load job completes.
    """
    bucket = GCS_CLIENT.bucket(BUCKET_NAME)

    meta_suffix = (
        f"\t{gcs_prefix}"
        f"\t{data_date.isoformat()}"
        f"\t{load_timestamp}"
        f"\t{blob_name}"
    ).encode("utf-8")
    meta_header = b"\t_gcs_prefix\t_data_date\t_load_timestamp\t_source_filename"

    # uuid suffix: two runs of the same date must never share a temp path —
    # a collision corrupts the stream and 404s the loser's cleanup.
    temp_blob_name = f"_temp/{uuid.uuid4().hex[:8]}-{blob_name.replace('.zip', '.tsv.gz')}"
    temp_blob = bucket.blob(temp_blob_name)
    temp_blob.content_type = "application/gzip"

    print(f"    Streaming {blob_name} → {temp_blob_name}...")
    try:
        with bucket.blob(blob_name).open("rb", chunk_size=32 * 1024 * 1024) as zip_stream, \
             temp_blob.open("wb", chunk_size=8 * 1024 * 1024) as gzip_dest, \
             zipfile.ZipFile(zip_stream) as zf:
            tsv_name = zf.namelist()[0]
            with zf.open(tsv_name) as f, gzip.GzipFile(fileobj=gzip_dest, mode="wb", compresslevel=1) as gz:
                # Validate header (first line only)
                header_line = f.readline().rstrip(b"\r\n")
                actual_headers = header_line.decode("utf-8").split("\t")
                expected = EXPECTED_HEADERS.get(category)
                pad = b""
                columns = actual_headers
                legacy_cat = LEGACY_CATEGORY.get(category)
                if legacy_cat and actual_headers == EXPECTED_HEADERS[legacy_cat]:
                    # Known old format with an incompatible grain — keep the raw
                    # data, but in its own Bronze table.
                    print(f"    {blob_name}: legacy {category} schema — routing to {legacy_cat}")
                    category = legacy_cat
                elif expected and actual_headers != expected:
                    if actual_headers == expected[:len(actual_headers)]:
                        # Older snapshot from before X appended newer columns:
                        # write the full current header and pad every row with
                        # empty values so the missing columns load as NULLs.
                        missing = expected[len(actual_headers):]
                        pad = b"\t" * len(missing)
                        print(f"    {blob_name}: missing trailing column(s) {missing} — padding with NULLs")
                        header_line = "\t".join(expected).encode("utf-8")
                        columns = expected
                    elif (
                        set(actual_headers) < set(expected)
                        and len(set(actual_headers)) == len(actual_headers)
                    ):
                        # Older snapshot where a newer column was later INSERTED
                        # mid-header (e.g. batSignals apiXlFeedEligibleAtMillis
                        # before sourceLinks): every present column name is known,
                        # so load by NAME — the file keeps its own header and the
                        # BQ load schema is built from it; absent destination
                        # columns fill with NULL. Values can never land in the
                        # wrong column because names, not positions, drive the
                        # append. Renamed/unknown columns still hard-fail below.
                        missing = [c for c in expected if c not in actual_headers]
                        print(f"    {blob_name}: known-column subset header — loading by name, NULL for {missing}")
                    else:
                        # Renamed/unknown columns: refuse — a wrong guess here
                        # would silently scramble Bronze.
                        raise ValueError(
                            f"{blob_name}: header mismatch.\n"
                            f"  Expected: {expected}\n  Got:      {actual_headers}"
                        )
                gz.write(header_line + meta_header + b"\n")
                row_suffix = pad + meta_suffix

                # Process data in 64 MB chunks — ~20x faster than line-by-line enumeration.
                # Lines whose field count doesn't match the header are dropped
                # (some historical shards carry corrupt rows mid-file); the load
                # hard-fails if more than 0.5% of a shard is malformed so mass
                # corruption can never pass silently.
                # Raw rows always carry the file's own column count (padding for
                # missing trailing columns is appended via row_suffix afterwards).
                n_tabs = len(actual_headers) - 1
                dropped = 0
                total_lines = 0
                leftover = b""
                while True:
                    chunk = f.read(64 * 1024 * 1024)
                    if not chunk:
                        if leftover:
                            stripped = leftover.rstrip(b"\r")
                            total_lines += 1
                            if stripped.count(b"\t") == n_tabs:
                                gz.write(stripped + row_suffix + b"\n")
                            else:
                                dropped += 1
                        break
                    data = leftover + chunk
                    lines = data.split(b"\n")
                    leftover = lines[-1]
                    for line in lines[:-1]:
                        stripped = line.rstrip(b"\r")
                        if stripped:
                            total_lines += 1
                            if stripped.count(b"\t") == n_tabs:
                                gz.write(stripped + row_suffix + b"\n")
                            else:
                                dropped += 1
                if dropped:
                    print(f"    {blob_name}: dropped {dropped:,} malformed line(s) "
                          f"of {total_lines:,} ({100 * dropped / total_lines:.4f}%)")
                    if dropped > max(100, total_lines // 200):
                        raise ValueError(
                            f"{blob_name}: {dropped:,} of {total_lines:,} lines malformed "
                            f"(> 0.5% threshold) — refusing to load a mostly-broken shard"
                        )
    except BaseException:
        # BlobWriter can finalize a truncated object on abnormal exit — remove it
        try:
            temp_blob.delete()
        except Exception:
            pass
        raise

    return f"gs://{BUCKET_NAME}/{temp_blob_name}", temp_blob_name, category, columns
