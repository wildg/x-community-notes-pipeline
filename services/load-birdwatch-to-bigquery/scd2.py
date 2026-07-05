"""SCD Type 2 logic for gold.dim_notes and gold.dim_users.

Reads from silver.* views (deduped, typed, snake_cased).
Writes to gold.dim_notes and gold.dim_users.

Four steps per dimension:
  1.  MERGE  — close CHANGED records (UPDATE only; window functions can't appear
               in MERGE VALUES, so new-record inserts are done separately)
  1b. INSERT — add brand-new records with unique surrogate keys via ROW_NUMBER()
  2.  UPDATE — mark DELETED records (in gold but absent from silver)
  3.  INSERT — replacement current rows for records closed in step 1
"""

from datetime import date, timedelta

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


def _hash_concat_expr(cols: list[str], null_sentinel: str = "") -> str:
    """Return a BigQuery TO_HEX(MD5(CONCAT(...))) expression over the given columns."""
    parts = [f"IFNULL(CAST({c} AS STRING), '{null_sentinel}')" for c in cols]
    return "TO_HEX(MD5(CONCAT(" + ", '|', ".join(parts) + ")))"


def _run_query(sql: str, description: str) -> None:
    job = BQ_CLIENT.query(sql)
    job.result()
    print(f"  ✓ {description}")


# ---------------------------------------------------------------------------
# dim_notes
# ---------------------------------------------------------------------------

def merge_dim_notes(reference_date: date) -> None:
    """Run the full SCD2 pipeline for gold.dim_notes."""
    yesterday = reference_date - timedelta(days=1)

    # Row hash covers all tracked attribute columns + creator_type (derived from enrollment)
    hash_expr = _hash_concat_expr(NOTES_TRACKED_COLS)
    # creator_type is a join-derived alias inside the subquery; inline its expression in the hash
    creator_hash = hash_expr.replace("creator_type", "IFNULL(u.creator_type, 'Unknown')")

    # Reusable source subquery: silver.notes joined to silver.user_enrollment for creator_type
    source = f"""(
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
            IFNULL(u.creator_type, 'Unknown') AS creator_type,
            {creator_hash} AS row_hash
        FROM `{PROJECT}.silver.notes` n
        LEFT JOIN `{PROJECT}.silver.user_enrollment` u
            ON n.author_participant_id = u.participant_id
    )"""

    cols = """note_sk, note_id, author_participant_id, tweet_id, created_at_millis, created_at,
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

    src_fields = """src.note_id, src.author_participant_id, src.tweet_id,
        src.created_at_millis, src.created_at, src.classification,
        src.believable, src.harmful, src.validation_difficulty,
        src.misleading_other, src.misleading_factual_error, src.misleading_manipulated_media,
        src.misleading_outdated_information, src.misleading_missing_important_context,
        src.misleading_unverified_claim_as_fact, src.misleading_satire,
        src.not_misleading_other, src.not_misleading_factually_correct,
        src.not_misleading_outdated_but_not_when_written, src.not_misleading_clearly_satire,
        src.not_misleading_personal_opinion, src.trustworthy_sources, src.summary,
        src.is_media_note, src.is_collaborative_note, src.creator_type, src.row_hash"""

    scd_tail = f"DATE '{reference_date}', NULL, TRUE, FALSE, NULL, CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()"

    # Step 1: Close CHANGED records only (no INSERT here — see step 1b)
    _run_query(f"""
    MERGE `{PROJECT}.gold.dim_notes` AS target
    USING {source} AS source
    ON target.note_id = source.note_id AND target.is_current = TRUE
    WHEN MATCHED AND target.row_hash != source.row_hash THEN
        UPDATE SET
            valid_to      = DATE '{yesterday}',
            is_current    = FALSE,
            dw_updated_at = CURRENT_TIMESTAMP()
    ;""", "dim_notes: MERGE (close changed)")

    # Step 1b: Insert brand-new records (note_id never seen in gold)
    _run_query(f"""
    INSERT INTO `{PROJECT}.gold.dim_notes` ({cols})
    SELECT
        (SELECT IFNULL(MAX(note_sk), 0) FROM `{PROJECT}.gold.dim_notes`)
            + ROW_NUMBER() OVER (ORDER BY src.note_id),
        {src_fields}, {scd_tail}
    FROM {source} AS src
    WHERE NOT EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_notes` g WHERE g.note_id = src.note_id
    );""", "dim_notes: INSERT (new)")

    # Step 2: Mark deleted records (current in gold, absent from silver)
    _run_query(f"""
    UPDATE `{PROJECT}.gold.dim_notes` t
    SET
        valid_to            = DATE '{yesterday}',
        is_current          = FALSE,
        is_deleted          = TRUE,
        deleted_detected_at = DATE '{reference_date}',
        dw_updated_at       = CURRENT_TIMESTAMP()
    WHERE t.is_current = TRUE
      AND NOT EXISTS (
          SELECT 1 FROM `{PROJECT}.silver.notes` s WHERE s.note_id = t.note_id
      );""", "dim_notes: UPDATE (deleted)")

    # Step 3: Insert replacement current rows for records closed in step 1
    _run_query(f"""
    INSERT INTO `{PROJECT}.gold.dim_notes` ({cols})
    SELECT
        (SELECT IFNULL(MAX(note_sk), 0) FROM `{PROJECT}.gold.dim_notes`)
            + ROW_NUMBER() OVER (ORDER BY src.note_id),
        {src_fields}, {scd_tail}
    FROM {source} AS src
    WHERE EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_notes` closed
        WHERE closed.note_id   = src.note_id
          AND closed.is_current = FALSE
          AND closed.valid_to   = DATE '{yesterday}'
    )
    AND NOT EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_notes` cur
        WHERE cur.note_id = src.note_id AND cur.is_current = TRUE
    );""", "dim_notes: INSERT (changed replacements)")


# ---------------------------------------------------------------------------
# dim_users
# ---------------------------------------------------------------------------

def merge_dim_users(reference_date: date) -> None:
    """Run the full SCD2 pipeline for gold.dim_users."""
    yesterday = reference_date - timedelta(days=1)
    hash_expr = _hash_concat_expr(USERS_TRACKED_COLS)

    source = f"""(
        SELECT
            participant_id, enrollment_state, successful_rating_needed_to_earn_in,
            timestamp_of_last_state_change, last_state_changed_at,
            timestamp_of_last_earn_out, last_earn_out_at,
            modeling_population, modeling_group, number_of_times_earned_out,
            {hash_expr} AS row_hash
        FROM `{PROJECT}.silver.user_enrollment`
    )"""

    cols = """user_sk, participant_id, enrollment_state, successful_rating_needed_to_earn_in,
        timestamp_of_last_state_change, last_state_changed_at,
        timestamp_of_last_earn_out, last_earn_out_at,
        modeling_population, modeling_group, number_of_times_earned_out,
        row_hash, valid_from, valid_to, is_current, is_deleted,
        deleted_detected_at, dw_created_at, dw_updated_at"""

    src_fields = """src.participant_id, src.enrollment_state, src.successful_rating_needed_to_earn_in,
        src.timestamp_of_last_state_change, src.last_state_changed_at,
        src.timestamp_of_last_earn_out, src.last_earn_out_at,
        src.modeling_population, src.modeling_group, src.number_of_times_earned_out,
        src.row_hash"""

    scd_tail = f"DATE '{reference_date}', NULL, TRUE, FALSE, NULL, CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()"

    # Step 1: Close CHANGED records
    _run_query(f"""
    MERGE `{PROJECT}.gold.dim_users` AS target
    USING {source} AS source
    ON target.participant_id = source.participant_id AND target.is_current = TRUE
    WHEN MATCHED AND target.row_hash != source.row_hash THEN
        UPDATE SET
            valid_to      = DATE '{yesterday}',
            is_current    = FALSE,
            dw_updated_at = CURRENT_TIMESTAMP()
    ;""", "dim_users: MERGE (close changed)")

    # Step 1b: Insert brand-new records
    _run_query(f"""
    INSERT INTO `{PROJECT}.gold.dim_users` ({cols})
    SELECT
        (SELECT IFNULL(MAX(user_sk), 0) FROM `{PROJECT}.gold.dim_users`)
            + ROW_NUMBER() OVER (ORDER BY src.participant_id),
        {src_fields}, {scd_tail}
    FROM {source} AS src
    WHERE NOT EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_users` g WHERE g.participant_id = src.participant_id
    );""", "dim_users: INSERT (new)")

    # Step 2: Mark deleted records
    _run_query(f"""
    UPDATE `{PROJECT}.gold.dim_users` t
    SET
        valid_to            = DATE '{yesterday}',
        is_current          = FALSE,
        is_deleted          = TRUE,
        deleted_detected_at = DATE '{reference_date}',
        dw_updated_at       = CURRENT_TIMESTAMP()
    WHERE t.is_current = TRUE
      AND NOT EXISTS (
          SELECT 1 FROM `{PROJECT}.silver.user_enrollment` s
          WHERE s.participant_id = t.participant_id
      );""", "dim_users: UPDATE (deleted)")

    # Step 3: Insert replacement current rows for records closed in step 1
    _run_query(f"""
    INSERT INTO `{PROJECT}.gold.dim_users` ({cols})
    SELECT
        (SELECT IFNULL(MAX(user_sk), 0) FROM `{PROJECT}.gold.dim_users`)
            + ROW_NUMBER() OVER (ORDER BY src.participant_id),
        {src_fields}, {scd_tail}
    FROM {source} AS src
    WHERE EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_users` closed
        WHERE closed.participant_id = src.participant_id
          AND closed.is_current      = FALSE
          AND closed.valid_to        = DATE '{yesterday}'
    )
    AND NOT EXISTS (
        SELECT 1 FROM `{PROJECT}.gold.dim_users` cur
        WHERE cur.participant_id = src.participant_id AND cur.is_current = TRUE
    );""", "dim_users: INSERT (changed replacements)")
