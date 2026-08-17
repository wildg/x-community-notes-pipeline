"""SCD Type 2 logic for gold.dim_notes and gold.dim_users.

Reads from the per-run silver.wrk_* materialized tables (see silver.py).
Writes to gold.dim_notes and gold.dim_users.

Design notes:
- All statements for a dimension run in ONE BigQuery script job, inside a
  transaction: a crash can never leave a record closed without a replacement
  current row. The source snapshot (with row hashes) is staged in a temp table
  so it is computed once, not once per statement.
- Interval semantics are HALF-OPEN: a version is active for
  valid_from <= d < valid_to, and valid_to IS NULL means current. A record
  created and changed on the same date yields a zero-length version instead of
  an impossible valid_to < valid_from range.
- Surrogate keys are FARM_FINGERPRINT(natural key || '|' || valid_from):
  deterministic (a rerun of the same date regenerates the same key), and safe
  under concurrent runs, unlike MAX(sk) + ROW_NUMBER().
- Row hash is MD5(TO_JSON_STRING(STRUCT(...))): field boundaries are
  unambiguous (no '|' separator collisions) and NULL is distinct from ''.
- The insert step adds a current row for every source record that lacks one.
  This single predicate covers brand-new keys, keys closed as changed earlier
  in the run, keys stranded without a current row by a historical crash, and
  previously deleted keys that reappear in the source.
- Deletion marking is skipped (with a loud warning) when the source snapshot
  shrank more than 20% versus the current dimension — a truncated upstream
  file must not mass-delete the dimension.
"""

from datetime import date

from google.cloud import bigquery

PROJECT = "birdwatch2025"
BQ_CLIENT = bigquery.Client()

NOTES_TRACKED_COLS = [
    "classification", "summary", "believable", "harmful", "validation_difficulty",
    "misleading_other", "misleading_factual_error", "misleading_manipulated_media",
    "misleading_outdated_information", "misleading_missing_important_context",
    "misleading_unverified_claim_as_fact", "misleading_satire",
    "not_misleading_other", "not_misleading_factually_correct",
    "not_misleading_outdated_but_not_when_written", "not_misleading_clearly_satire",
    "not_misleading_personal_opinion", "trustworthy_sources",
    "is_media_note", "is_collaborative_note", "creator_type",
]

USERS_TRACKED_COLS = [
    "enrollment_state", "modeling_population", "modeling_group",
    "number_of_times_earned_out", "successful_rating_needed_to_earn_in",
]

# If the source snapshot has fewer rows than this fraction of the current
# dimension, assume a truncated upstream file and skip deletion marking.
_DELETE_GUARD_RATIO = 0.8


def _hash_expr(cols: list[str]) -> str:
    """Row-hash expression: MD5 over a JSON-serialized struct of the tracked columns."""
    return f"TO_HEX(MD5(TO_JSON_STRING(STRUCT({', '.join(cols)}))))"


def _scalar(sql: str):
    return next(iter(BQ_CLIENT.query(sql).result()))[0]


def _should_skip_deletes(src_table: str, dim_table: str) -> bool:
    src_count = _scalar(f"SELECT COUNT(*) FROM `{PROJECT}.silver.{src_table}`")
    cur_count = _scalar(
        f"SELECT COUNT(*) FROM `{PROJECT}.gold.{dim_table}` WHERE is_current = TRUE"
    )
    if cur_count > 0 and src_count < _DELETE_GUARD_RATIO * cur_count:
        print(
            f"  ⚠ {dim_table}: source has {src_count:,} rows vs {cur_count:,} current "
            f"({src_count / cur_count:.0%}) — likely truncated {src_table}; "
            f"SKIPPING deletion marking for this run"
        )
        return True
    return False


def _run_scd2_script(
    dim_table: str,
    natural_key: str,
    sk_col: str,
    src_select: str,
    insert_cols: str,
    insert_src_fields: str,
    reference_date: date,
    skip_deletes: bool,
) -> None:
    """Build and run the full SCD2 script for one dimension as a single job."""
    ref = f"DATE '{reference_date}'"

    delete_step = "" if skip_deletes else f"""
    -- Step 2: mark deleted records (current in gold, absent from source)
    UPDATE `{PROJECT}.gold.{dim_table}` t
    SET valid_to            = {ref},
        is_current          = FALSE,
        is_deleted          = TRUE,
        deleted_detected_at = {ref},
        dw_updated_at       = CURRENT_TIMESTAMP()
    WHERE t.is_current = TRUE
      AND NOT EXISTS (SELECT 1 FROM src s WHERE s.{natural_key} = t.{natural_key});
    """

    script = f"""
    -- Source snapshot staged once; all steps below read it
    CREATE TEMP TABLE src AS {src_select};

    BEGIN TRANSACTION;

    -- Step 1: close CHANGED records (half-open: valid_to = reference date)
    MERGE `{PROJECT}.gold.{dim_table}` AS target
    USING src AS source
    ON target.{natural_key} = source.{natural_key} AND target.is_current = TRUE
    WHEN MATCHED AND target.row_hash != source.row_hash THEN
        UPDATE SET
            valid_to      = {ref},
            is_current    = FALSE,
            dw_updated_at = CURRENT_TIMESTAMP();
    {delete_step}
    -- Step 3: insert a current row for every source record that lacks one
    -- (new keys, keys closed in step 1, stranded keys, reappearing deleted keys)
    INSERT INTO `{PROJECT}.gold.{dim_table}` ({insert_cols})
    SELECT
        FARM_FINGERPRINT(CONCAT(CAST(src.{natural_key} AS STRING), '|', '{reference_date}')) AS {sk_col},
        {insert_src_fields},
        {ref}, CAST(NULL AS DATE), TRUE, FALSE, CAST(NULL AS DATE),
        CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()
    FROM src
    WHERE NOT EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.{dim_table}` g
        WHERE g.{natural_key} = src.{natural_key} AND g.is_current = TRUE
    );

    COMMIT TRANSACTION;
    """
    BQ_CLIENT.query(script).result()
    print(f"  ✓ {dim_table}: SCD2 applied for {reference_date} (single transaction)")


# ---------------------------------------------------------------------------
# dim_notes
# ---------------------------------------------------------------------------

def merge_dim_notes(reference_date: date) -> None:
    """Run the full SCD2 pipeline for gold.dim_notes."""
    # creator_type is computed in the inner select, so the hash can reference it
    # as a plain column — no string surgery on the hash expression.
    src_select = f"""(
        WITH base AS (
            SELECT
                n.note_id, n.author_participant_id, n.tweet_id,
                n.created_at_millis, n.created_at, n.classification,
                n.believable, n.harmful, n.validation_difficulty,
                n.misleading_other, n.misleading_factual_error, n.misleading_manipulated_media,
                n.misleading_outdated_information, n.misleading_missing_important_context,
                n.misleading_unverified_claim_as_fact, n.misleading_satire,
                n.not_misleading_other, n.not_misleading_factually_correct,
                n.not_misleading_outdated_but_not_when_written, n.not_misleading_clearly_satire,
                n.not_misleading_personal_opinion, n.trustworthy_sources, n.summary,
                n.is_media_note, n.is_collaborative_note,
                IFNULL(u.creator_type, 'Unknown') AS creator_type
            FROM `{PROJECT}.silver.wrk_notes` n
            LEFT JOIN `{PROJECT}.silver.wrk_user_enrollment` u
                ON n.author_participant_id = u.participant_id
        )
        SELECT base.*, {_hash_expr(NOTES_TRACKED_COLS)} AS row_hash
        FROM base
    )"""

    insert_cols = """note_sk, note_id, author_participant_id, tweet_id, created_at_millis, created_at,
        classification, believable, harmful, validation_difficulty,
        misleading_other, misleading_factual_error, misleading_manipulated_media,
        misleading_outdated_information, misleading_missing_important_context,
        misleading_unverified_claim_as_fact, misleading_satire,
        not_misleading_other, not_misleading_factually_correct,
        not_misleading_outdated_but_not_when_written, not_misleading_clearly_satire,
        not_misleading_personal_opinion, trustworthy_sources, summary,
        is_media_note, is_collaborative_note, creator_type, row_hash,
        valid_from, valid_to, is_current, is_deleted,
        deleted_detected_at, dw_created_at, dw_updated_at"""

    insert_src_fields = """src.note_id, src.author_participant_id, src.tweet_id,
        src.created_at_millis, src.created_at, src.classification,
        src.believable, src.harmful, src.validation_difficulty,
        src.misleading_other, src.misleading_factual_error, src.misleading_manipulated_media,
        src.misleading_outdated_information, src.misleading_missing_important_context,
        src.misleading_unverified_claim_as_fact, src.misleading_satire,
        src.not_misleading_other, src.not_misleading_factually_correct,
        src.not_misleading_outdated_but_not_when_written, src.not_misleading_clearly_satire,
        src.not_misleading_personal_opinion, src.trustworthy_sources, src.summary,
        src.is_media_note, src.is_collaborative_note, src.creator_type, src.row_hash"""

    _run_scd2_script(
        dim_table="dim_notes",
        natural_key="note_id",
        sk_col="note_sk",
        src_select=src_select,
        insert_cols=insert_cols,
        insert_src_fields=insert_src_fields,
        reference_date=reference_date,
        skip_deletes=_should_skip_deletes("wrk_notes", "dim_notes"),
    )


# ---------------------------------------------------------------------------
# dim_users
# ---------------------------------------------------------------------------

def merge_dim_users(reference_date: date) -> None:
    """Run the full SCD2 pipeline for gold.dim_users."""
    src_select = f"""(
        SELECT
            participant_id, enrollment_state, successful_rating_needed_to_earn_in,
            timestamp_of_last_state_change, last_state_changed_at,
            timestamp_of_last_earn_out, last_earn_out_at,
            modeling_population, modeling_group, number_of_times_earned_out,
            {_hash_expr(USERS_TRACKED_COLS)} AS row_hash
        FROM `{PROJECT}.silver.wrk_user_enrollment`
    )"""

    insert_cols = """user_sk, participant_id, enrollment_state, successful_rating_needed_to_earn_in,
        timestamp_of_last_state_change, last_state_changed_at,
        timestamp_of_last_earn_out, last_earn_out_at,
        modeling_population, modeling_group, number_of_times_earned_out,
        row_hash, valid_from, valid_to, is_current, is_deleted,
        deleted_detected_at, dw_created_at, dw_updated_at"""

    insert_src_fields = """src.participant_id, src.enrollment_state, src.successful_rating_needed_to_earn_in,
        src.timestamp_of_last_state_change, src.last_state_changed_at,
        src.timestamp_of_last_earn_out, src.last_earn_out_at,
        src.modeling_population, src.modeling_group, src.number_of_times_earned_out,
        src.row_hash"""

    _run_scd2_script(
        dim_table="dim_users",
        natural_key="participant_id",
        sk_col="user_sk",
        src_select=src_select,
        insert_cols=insert_cols,
        insert_src_fields=insert_src_fields,
        reference_date=reference_date,
        skip_deletes=_should_skip_deletes("wrk_user_enrollment", "dim_users"),
    )
