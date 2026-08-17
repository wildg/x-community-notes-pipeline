-- Gold layer: BI-ready fact tables
-- All facts are fed from silver.* views via daily INSERT/MERGE in load_facts.py
-- Deduplication enforced by ETL (INSERT WHERE NOT EXISTS / MERGE ON natural key)
--
-- Run after 03_gold_dimensions.sql

-- Fact: Ratings
-- Grain: one row per (note_id, rater_participant_id)
-- Append-only — ratings are immutable once submitted
CREATE OR REPLACE TABLE `birdwatch2025.gold.fact_ratings` (
    rating_sk                                       INT64,          -- FARM_FINGERPRINT(note_id || '|' || rater_participant_id)
    -- Dimension foreign keys
    note_id                                         INT64       NOT NULL,
    note_sk                                         INT64,          -- FK → dim_notes.note_sk (current at load time)
    rater_participant_id                            STRING      NOT NULL,
    rater_user_sk                                   INT64,          -- FK → dim_users.user_sk (current at load time)
    rating_date_id                                  DATE,           -- FK → dim_date.date_id
    -- Source fields (from silver.ratings — already typed and snake_cased)
    created_at_millis                               INT64,
    created_at                                      TIMESTAMP,
    version                                         INT64,
    agree                                           INT64,
    disagree                                        INT64,
    helpful                                         INT64,
    not_helpful                                     INT64,
    helpfulness_level                               STRING,
    helpful_other                                   INT64,
    helpful_informative                             INT64,
    helpful_clear                                   INT64,
    helpful_empathetic                              INT64,
    helpful_good_sources                            INT64,
    helpful_unique_context                          INT64,
    helpful_addresses_claim                         INT64,
    helpful_important_context                       INT64,
    helpful_unbiased_language                       INT64,
    not_helpful_other                               INT64,
    not_helpful_incorrect                           INT64,
    not_helpful_sources_missing_or_unreliable       INT64,
    not_helpful_opinion_speculation_or_bias         INT64,
    not_helpful_missing_key_points                  INT64,
    not_helpful_outdated                            INT64,
    not_helpful_hard_to_understand                  INT64,
    not_helpful_argumentative_or_biased             INT64,
    not_helpful_off_topic                           INT64,
    not_helpful_spam_harassment_or_abuse            INT64,
    not_helpful_irrelevant_sources                  INT64,
    not_helpful_opinion_speculation                 INT64,
    not_helpful_note_not_needed                     INT64,
    rated_on_tweet_id                               INT64,
    rating_source_bucketed                          STRING,
    suggestion                                      STRING,
    suggestion_id                                   INT64,
    dw_created_at                                   TIMESTAMP
)
PARTITION BY rating_date_id
CLUSTER BY note_id, rater_participant_id;

-- Fact: Note Status Snapshots
-- Grain: one row per (note_id, timestamp_minute_of_final_scoring_output)
-- Append-only — each scoring run is a unique immutable snapshot
CREATE OR REPLACE TABLE `birdwatch2025.gold.fact_note_status_snapshots` (
    status_snapshot_sk                                      INT64,  -- FARM_FINGERPRINT(note_id || '|' || timestamp_minute_of_final_scoring_output)
    -- Dimension foreign keys
    note_id                                                 INT64       NOT NULL,
    note_sk                                                 INT64,
    note_author_participant_id                              STRING,
    author_user_sk                                          INT64,
    snapshot_date_id                                        DATE,
    -- Source fields (from silver.note_status_history)
    note_created_at_millis                                  INT64,
    note_created_at                                         TIMESTAMP,
    timestamp_millis_of_first_non_nmr_status                INT64,
    first_non_nmr_status_at                                 TIMESTAMP,
    first_non_nmr_status                                    STRING,
    timestamp_millis_of_current_status                      INT64,
    current_status_changed_at                               TIMESTAMP,
    current_status                                          STRING,
    timestamp_millis_of_latest_non_nmr_status               INT64,
    latest_non_nmr_status_at                                TIMESTAMP,
    most_recent_non_nmr_status                              STRING,
    timestamp_millis_of_status_lock                         INT64,
    status_locked_at                                        TIMESTAMP,
    locked_status                                           STRING,
    timestamp_millis_of_retro_lock                          INT64,
    retro_locked_at                                         TIMESTAMP,
    current_core_status                                     STRING,
    current_expansion_status                                STRING,
    current_group_status                                    STRING,
    current_decided_by                                      STRING,
    current_modeling_group                                  INT64,
    timestamp_millis_of_most_recent_status_change           INT64,
    most_recent_status_changed_at                           TIMESTAMP,
    timestamp_millis_of_nmr_due_to_min_stable_crh_time      INT64,
    current_multi_group_status                              STRING,
    current_modeling_multi_group                            INT64,
    timestamp_minute_of_final_scoring_output                INT64,  -- natural dedup key (with note_id)
    timestamp_millis_of_first_nmr_due_to_min_stable_crh_time INT64,
    dw_created_at                                           TIMESTAMP
)
PARTITION BY snapshot_date_id
CLUSTER BY note_id;

-- Fact: Note Requests
-- Grain: one row per tweet_id — upserted daily via MERGE
CREATE OR REPLACE TABLE `birdwatch2025.gold.fact_note_requests` (
    tweet_id                                    INT64       NOT NULL,   -- natural key
    note_request_feed_eligible_at_millis        INT64,
    note_request_feed_eligible_at               TIMESTAMP,
    api_small_feed_eligible_at_millis           INT64,
    api_small_feed_eligible_at                  TIMESTAMP,
    api_large_feed_eligible_at_millis           INT64,
    api_large_feed_eligible_at                  TIMESTAMP,
    api_xl_feed_eligible_at_millis              INT64,
    api_xl_feed_eligible_at                     TIMESTAMP,
    source_links                                STRING,     -- raw JSON array string
    suggestions                                 STRING,     -- raw JSON array string
    dw_created_at                               TIMESTAMP,
    dw_updated_at                               TIMESTAMP
)
CLUSTER BY tweet_id;
