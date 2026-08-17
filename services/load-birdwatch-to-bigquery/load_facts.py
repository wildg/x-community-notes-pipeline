"""Load Gold fact tables from the per-run silver.wrk_* materialized tables.

- fact_ratings: INSERT new rows only (dedup on note_id, rater_participant_id).
  The source is watermark-filtered: ratings are immutable and the source file is
  cumulative, so only rows created since (last loaded created_at - 7 days) are
  offered to the anti-join. The 7-day overlap absorbs late-arriving rows; the
  anti-join still guarantees exactness inside the window.
- fact_note_status_snapshots: INSERT new scoring runs only
  (dedup on note_id, timestamp_minute_of_final_scoring_output)
- fact_note_requests: MERGE (upsert) on tweet_id

Surrogate keys are FARM_FINGERPRINT over the natural dedup key: deterministic,
safe under concurrency, and no full-table MAX() scan per load.
"""

from datetime import date, timedelta, timezone

from google.cloud import bigquery

PROJECT = "birdwatch2025"
BQ_CLIENT = bigquery.Client()

_RATINGS_OVERLAP_DAYS = 7


def _run_query(sql: str, description: str) -> None:
    job = BQ_CLIENT.query(sql)
    job.result()
    print(f"  ✓ {description}")


def _ratings_watermark_filter() -> str:
    """Return a WHERE-clause fragment limiting source ratings to the incremental window."""
    row = next(iter(BQ_CLIENT.query(
        f"SELECT MAX(created_at) AS wm FROM `{PROJECT}.gold.fact_ratings`"
    ).result()))
    if row.wm is None:
        return ""  # first load: take everything
    window_start = (row.wm - timedelta(days=_RATINGS_OVERLAP_DAYS)).astimezone(timezone.utc)
    return f"AND s.created_at >= TIMESTAMP '{window_start:%Y-%m-%d %H:%M:%S}+00'"


def load_fact_ratings(reference_date: date) -> None:
    """Insert new ratings from silver.wrk_ratings into gold.fact_ratings.

    Skips rows where (note_id, rater_participant_id) already exists in gold.
    Joins dim_notes and dim_users to populate surrogate keys.
    """
    watermark_filter = _ratings_watermark_filter()
    sql = f"""
    INSERT INTO `{PROJECT}.gold.fact_ratings` (
        rating_sk, note_id, note_sk, rater_participant_id, rater_user_sk, rating_date_id,
        created_at_millis, created_at, version, agree, disagree, helpful, not_helpful,
        helpfulness_level, helpful_other, helpful_informative, helpful_clear, helpful_empathetic,
        helpful_good_sources, helpful_unique_context, helpful_addresses_claim,
        helpful_important_context, helpful_unbiased_language,
        not_helpful_other, not_helpful_incorrect, not_helpful_sources_missing_or_unreliable,
        not_helpful_opinion_speculation_or_bias, not_helpful_missing_key_points,
        not_helpful_outdated, not_helpful_hard_to_understand, not_helpful_argumentative_or_biased,
        not_helpful_off_topic, not_helpful_spam_harassment_or_abuse,
        not_helpful_irrelevant_sources, not_helpful_opinion_speculation, not_helpful_note_not_needed,
        rated_on_tweet_id, rating_source_bucketed, suggestion, suggestion_id, dw_created_at
    )
    SELECT
        FARM_FINGERPRINT(CONCAT(CAST(s.note_id AS STRING), '|', s.rater_participant_id)) AS rating_sk,
        s.note_id,
        d.note_sk,
        s.rater_participant_id,
        u.user_sk AS rater_user_sk,
        DATE(s.created_at) AS rating_date_id,
        s.created_at_millis, s.created_at,
        s.version, s.agree, s.disagree, s.helpful, s.not_helpful,
        s.helpfulness_level, s.helpful_other, s.helpful_informative, s.helpful_clear,
        s.helpful_empathetic, s.helpful_good_sources, s.helpful_unique_context,
        s.helpful_addresses_claim, s.helpful_important_context, s.helpful_unbiased_language,
        s.not_helpful_other, s.not_helpful_incorrect, s.not_helpful_sources_missing_or_unreliable,
        s.not_helpful_opinion_speculation_or_bias, s.not_helpful_missing_key_points,
        s.not_helpful_outdated, s.not_helpful_hard_to_understand,
        s.not_helpful_argumentative_or_biased, s.not_helpful_off_topic,
        s.not_helpful_spam_harassment_or_abuse, s.not_helpful_irrelevant_sources,
        s.not_helpful_opinion_speculation, s.not_helpful_note_not_needed,
        s.rated_on_tweet_id, s.rating_source_bucketed, s.suggestion, s.suggestion_id,
        CURRENT_TIMESTAMP()
    FROM `{PROJECT}.silver.wrk_ratings` s
    LEFT JOIN `{PROJECT}.gold.fact_ratings` existing
        ON s.note_id = existing.note_id
       AND s.rater_participant_id = existing.rater_participant_id
    LEFT JOIN `{PROJECT}.gold.dim_notes` d
        ON s.note_id = d.note_id AND d.is_current = TRUE
    LEFT JOIN `{PROJECT}.gold.dim_users` u
        ON s.rater_participant_id = u.participant_id AND u.is_current = TRUE
    WHERE existing.note_id IS NULL
      {watermark_filter};
    """
    _run_query(sql, "fact_ratings: INSERT new rows"
                    + (" (watermark-filtered)" if watermark_filter else " (initial full load)"))


def load_fact_note_status_snapshots(reference_date: date) -> None:
    """Insert new scoring snapshots from silver.wrk_note_status_history.

    Dedup key: (note_id, timestamp_minute_of_final_scoring_output).
    """
    sql = f"""
    INSERT INTO `{PROJECT}.gold.fact_note_status_snapshots` (
        status_snapshot_sk, note_id, note_sk, note_author_participant_id, author_user_sk,
        snapshot_date_id, note_created_at_millis, note_created_at,
        timestamp_millis_of_first_non_nmr_status, first_non_nmr_status_at, first_non_nmr_status,
        timestamp_millis_of_current_status, current_status_changed_at, current_status,
        timestamp_millis_of_latest_non_nmr_status, latest_non_nmr_status_at, most_recent_non_nmr_status,
        timestamp_millis_of_status_lock, status_locked_at, locked_status,
        timestamp_millis_of_retro_lock, retro_locked_at,
        current_core_status, current_expansion_status, current_group_status,
        current_decided_by, current_modeling_group,
        timestamp_millis_of_most_recent_status_change, most_recent_status_changed_at,
        timestamp_millis_of_nmr_due_to_min_stable_crh_time,
        current_multi_group_status, current_modeling_multi_group,
        timestamp_minute_of_final_scoring_output,
        timestamp_millis_of_first_nmr_due_to_min_stable_crh_time,
        dw_created_at
    )
    SELECT
        FARM_FINGERPRINT(CONCAT(
            CAST(s.note_id AS STRING), '|',
            IFNULL(CAST(s.timestamp_minute_of_final_scoring_output AS STRING), '')
        )) AS status_snapshot_sk,
        s.note_id,
        d.note_sk,
        s.note_author_participant_id,
        u.user_sk AS author_user_sk,
        DATE '{reference_date}' AS snapshot_date_id,
        s.created_at_millis AS note_created_at_millis,
        s.created_at AS note_created_at,
        s.timestamp_millis_of_first_non_nmr_status, s.first_non_nmr_status_at, s.first_non_nmr_status,
        s.timestamp_millis_of_current_status, s.current_status_changed_at, s.current_status,
        s.timestamp_millis_of_latest_non_nmr_status, s.latest_non_nmr_status_at, s.most_recent_non_nmr_status,
        s.timestamp_millis_of_status_lock, s.status_locked_at, s.locked_status,
        s.timestamp_millis_of_retro_lock, s.retro_locked_at,
        s.current_core_status, s.current_expansion_status, s.current_group_status,
        s.current_decided_by, s.current_modeling_group,
        s.timestamp_millis_of_most_recent_status_change, s.most_recent_status_changed_at,
        s.timestamp_millis_of_nmr_due_to_min_stable_crh_time,
        s.current_multi_group_status, s.current_modeling_multi_group,
        s.timestamp_minute_of_final_scoring_output,
        s.timestamp_millis_of_first_nmr_due_to_min_stable_crh_time,
        CURRENT_TIMESTAMP()
    FROM `{PROJECT}.silver.wrk_note_status_history` s
    LEFT JOIN `{PROJECT}.gold.fact_note_status_snapshots` existing
        ON s.note_id = existing.note_id
       AND s.timestamp_minute_of_final_scoring_output = existing.timestamp_minute_of_final_scoring_output
    LEFT JOIN `{PROJECT}.gold.dim_notes` d
        ON s.note_id = d.note_id AND d.is_current = TRUE
    LEFT JOIN `{PROJECT}.gold.dim_users` u
        ON s.note_author_participant_id = u.participant_id AND u.is_current = TRUE
    WHERE existing.note_id IS NULL;
    """
    _run_query(sql, "fact_note_status_snapshots: INSERT new scoring runs")


def load_fact_note_requests() -> None:
    """Upsert note requests from silver.wrk_note_requests into gold.fact_note_requests via MERGE."""
    sql = f"""
    MERGE `{PROJECT}.gold.fact_note_requests` AS target
    USING `{PROJECT}.silver.wrk_note_requests` AS source
    ON target.tweet_id = source.tweet_id

    WHEN MATCHED THEN UPDATE SET
        note_request_feed_eligible_at_millis = source.note_request_feed_eligible_at_millis,
        note_request_feed_eligible_at        = source.note_request_feed_eligible_at,
        api_small_feed_eligible_at_millis    = source.api_small_feed_eligible_at_millis,
        api_small_feed_eligible_at           = source.api_small_feed_eligible_at,
        api_large_feed_eligible_at_millis    = source.api_large_feed_eligible_at_millis,
        api_large_feed_eligible_at           = source.api_large_feed_eligible_at,
        api_xl_feed_eligible_at_millis       = source.api_xl_feed_eligible_at_millis,
        api_xl_feed_eligible_at              = source.api_xl_feed_eligible_at,
        source_links                         = source.source_links,
        suggestions                          = source.suggestions,
        dw_updated_at                        = CURRENT_TIMESTAMP()

    WHEN NOT MATCHED BY TARGET THEN INSERT (
        tweet_id,
        note_request_feed_eligible_at_millis, note_request_feed_eligible_at,
        api_small_feed_eligible_at_millis,    api_small_feed_eligible_at,
        api_large_feed_eligible_at_millis,    api_large_feed_eligible_at,
        api_xl_feed_eligible_at_millis,       api_xl_feed_eligible_at,
        source_links, suggestions,
        dw_created_at, dw_updated_at
    ) VALUES (
        source.tweet_id,
        source.note_request_feed_eligible_at_millis, source.note_request_feed_eligible_at,
        source.api_small_feed_eligible_at_millis,    source.api_small_feed_eligible_at,
        source.api_large_feed_eligible_at_millis,    source.api_large_feed_eligible_at,
        source.api_xl_feed_eligible_at_millis,       source.api_xl_feed_eligible_at,
        source.source_links, source.suggestions,
        CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()
    );
    """
    _run_query(sql, "fact_note_requests: MERGE (upsert on tweet_id)")
