-- Gold layer: BI-ready SCD Type 2 dimension tables
-- Fed from silver.wrk_* materialized snapshots via daily transactional script in scd2.py
-- Primary/Foreign keys are informational only (NOT ENFORCED in BigQuery)
-- Surrogate keys (_sk) are FARM_FINGERPRINT(natural key || '|' || valid_from):
--   deterministic, collision-free under concurrency, NOT sequential
-- SCD2 interval semantics are HALF-OPEN: a version is active for
--   valid_from <= d < valid_to; valid_to IS NULL means current
--
-- Run: bq mk --dataset birdwatch2025:gold

-- Notes dimension — SCD Type 2
-- Natural key: note_id
-- SCD2 triggers: classification, summary, all misleading/notMisleading flags, trustworthySources, isMediaNote, isCollaborativeNote, creator_type
-- creator_type sourced from silver.wrk_user_enrollment at load time
CREATE OR REPLACE TABLE `birdwatch2025.gold.dim_notes` (
    -- Surrogate key (FARM_FINGERPRINT(note_id || '|' || valid_from))
    note_sk                                         INT64       NOT NULL,
    -- Natural key
    note_id                                         INT64       NOT NULL,
    -- Source attribute fields (frozen at time of version creation)
    author_participant_id                            STRING,
    tweet_id                                        INT64,
    created_at_millis                               INT64,
    created_at                                      TIMESTAMP,
    classification                                  STRING,
    believable                                      STRING,
    harmful                                         STRING,
    validation_difficulty                           STRING,
    misleading_other                                INT64,
    misleading_factual_error                        INT64,
    misleading_manipulated_media                    INT64,
    misleading_outdated_information                 INT64,
    misleading_missing_important_context            INT64,
    misleading_unverified_claim_as_fact             INT64,
    misleading_satire                               INT64,
    not_misleading_other                            INT64,
    not_misleading_factually_correct                INT64,
    not_misleading_outdated_but_not_when_written    INT64,
    not_misleading_clearly_satire                   INT64,
    not_misleading_personal_opinion                 INT64,
    trustworthy_sources                             INT64,
    summary                                         STRING,
    is_media_note                                   INT64,
    is_collaborative_note                           INT64,
    -- Derived at load time from silver.user_enrollment.creator_type
    creator_type                                    STRING,     -- 'AI' | 'Human' | 'Unknown'
    -- Row hash: MD5(TO_JSON_STRING(STRUCT(tracked cols))) — change detection
    row_hash                                        STRING,
    -- SCD Type 2 tracking (half-open: active for valid_from <= d < valid_to)
    valid_from                                      DATE        NOT NULL,
    valid_to                                        DATE,       -- EXCLUSIVE; NULL = current record
    is_current                                      BOOL        NOT NULL,
    is_deleted                                      BOOL        NOT NULL,
    deleted_detected_at                             DATE,
    -- ETL metadata
    dw_created_at                                   TIMESTAMP,
    dw_updated_at                                   TIMESTAMP
)
PARTITION BY valid_from
CLUSTER BY note_id, is_current;

-- Users / Enrollment dimension — SCD Type 2
-- Natural key: participant_id
-- SCD2 triggers: enrollment_state, modeling_population, modeling_group, number_of_times_earned_out
CREATE OR REPLACE TABLE `birdwatch2025.gold.dim_users` (
    user_sk                                         INT64       NOT NULL,
    participant_id                                  STRING      NOT NULL,
    enrollment_state                                STRING,
    successful_rating_needed_to_earn_in             INT64,
    timestamp_of_last_state_change                  INT64,
    last_state_changed_at                           TIMESTAMP,
    timestamp_of_last_earn_out                      INT64,
    last_earn_out_at                                TIMESTAMP,  -- NULL if source value = '1' (never earned out)
    modeling_population                             STRING,
    modeling_group                                  INT64,
    number_of_times_earned_out                      INT64,
    row_hash                                        STRING,
    -- SCD Type 2 tracking (half-open: active for valid_from <= d < valid_to)
    valid_from                                      DATE        NOT NULL,
    valid_to                                        DATE,       -- EXCLUSIVE; NULL = current record
    is_current                                      BOOL        NOT NULL,
    is_deleted                                      BOOL        NOT NULL,
    deleted_detected_at                             DATE,
    dw_created_at                                   TIMESTAMP,
    dw_updated_at                                   TIMESTAMP
)
PARTITION BY valid_from
CLUSTER BY participant_id, is_current;

-- Pipeline run log — written via INSERT DML (not streaming) in main.py
CREATE OR REPLACE TABLE `birdwatch2025.gold.pipeline_log` (
    run_id              STRING,         -- uuid4 hex, generated per run in main.py
    run_date            DATE        NOT NULL,
    gcs_prefix          STRING,
    data_date           DATE,
    status              STRING,         -- 'SUCCESS' | 'SUCCESS_BRONZE' | 'FAILED'
    notes_rows          INT64,
    ratings_rows        INT64,
    status_history_rows INT64,
    users_rows          INT64,
    requests_rows       INT64,
    error_message       STRING,
    started_at          TIMESTAMP,
    completed_at        TIMESTAMP
)
PARTITION BY run_date;
