-- Gold Mock: sample data for Power BI dashboard development
-- Schema is identical to birdwatch2025.gold; all six BI views are recreated here.
-- Use this dataset while the production pipeline is being finalized, then
-- re-point your PBI semantic model from gold_mock → gold.
--
-- Setup:
--   bq mk --dataset birdwatch2025:gold_mock
--   bq query --use_legacy_sql=false < sql/06_gold_mock.sql
--
-- Scenario summary (10 participants, 10 notes, 25 ratings, 15 scoring snapshots):
--   • 2 AI users  (enrollment_state = 'apiEarnedIn') writing 3 AI notes
--   • 5 Human users writing 7 Human notes
--   • 2 users have SCD2 history (enrollment_state changed)
--   • 1 note has SCD2 history (summary/classification updated)
--   • 1 note is soft-deleted (no longer in source)
--   • 3 notes → CURRENTLY_RATED_HELPFUL
--   • 2 notes → CURRENTLY_RATED_NOT_HELPFUL
--   • 4 notes → NEEDS_MORE_RATINGS (current)


-- ══════════════════════════════════════════════════════════════════════════════
-- DDL — identical column types and clustering as birdwatch2025.gold
-- ══════════════════════════════════════════════════════════════════════════════

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.dim_users` (
    user_sk                                         INT64       NOT NULL,
    participant_id                                  STRING      NOT NULL,
    enrollment_state                                STRING,
    successful_rating_needed_to_earn_in             INT64,
    timestamp_of_last_state_change                  INT64,
    last_state_changed_at                           TIMESTAMP,
    timestamp_of_last_earn_out                      INT64,
    last_earn_out_at                                TIMESTAMP,
    modeling_population                             STRING,
    modeling_group                                  INT64,
    number_of_times_earned_out                      INT64,
    row_hash                                        STRING,
    valid_from                                      DATE        NOT NULL,
    valid_to                                        DATE,
    is_current                                      BOOL        NOT NULL,
    is_deleted                                      BOOL        NOT NULL,
    deleted_detected_at                             DATE,
    dw_created_at                                   TIMESTAMP,
    dw_updated_at                                   TIMESTAMP
)
PARTITION BY valid_from
CLUSTER BY participant_id, is_current;

-- ─────────────────────────────────────────────────────────────────────────────

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.dim_notes` (
    note_sk                                         INT64       NOT NULL,
    note_id                                         INT64       NOT NULL,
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
    creator_type                                    STRING,
    row_hash                                        STRING,
    valid_from                                      DATE        NOT NULL,
    valid_to                                        DATE,
    is_current                                      BOOL        NOT NULL,
    is_deleted                                      BOOL        NOT NULL,
    deleted_detected_at                             DATE,
    dw_created_at                                   TIMESTAMP,
    dw_updated_at                                   TIMESTAMP
)
PARTITION BY valid_from
CLUSTER BY note_id, is_current;

-- ─────────────────────────────────────────────────────────────────────────────

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.fact_ratings` (
    rating_sk                                       INT64,
    note_id                                         INT64       NOT NULL,
    note_sk                                         INT64,
    rater_participant_id                            STRING      NOT NULL,
    rater_user_sk                                   INT64,
    rating_date_id                                  DATE,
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

-- ─────────────────────────────────────────────────────────────────────────────

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.fact_note_status_snapshots` (
    status_snapshot_sk                                      INT64,
    note_id                                                 INT64       NOT NULL,
    note_sk                                                 INT64,
    note_author_participant_id                              STRING,
    author_user_sk                                          INT64,
    snapshot_date_id                                        DATE,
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
    timestamp_minute_of_final_scoring_output                INT64,
    timestamp_millis_of_first_nmr_due_to_min_stable_crh_time INT64,
    dw_created_at                                           TIMESTAMP
)
PARTITION BY snapshot_date_id
CLUSTER BY note_id;

-- ─────────────────────────────────────────────────────────────────────────────

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.fact_note_requests` (
    tweet_id                                    INT64       NOT NULL,
    note_request_feed_eligible_at_millis        INT64,
    note_request_feed_eligible_at               TIMESTAMP,
    api_small_feed_eligible_at_millis           INT64,
    api_small_feed_eligible_at                  TIMESTAMP,
    api_large_feed_eligible_at_millis           INT64,
    api_large_feed_eligible_at                  TIMESTAMP,
    api_xl_feed_eligible_at_millis              INT64,
    api_xl_feed_eligible_at                     TIMESTAMP,
    source_links                                STRING,
    suggestions                                 STRING,
    dw_created_at                               TIMESTAMP,
    dw_updated_at                               TIMESTAMP
)
CLUSTER BY tweet_id;

-- ─────────────────────────────────────────────────────────────────────────────

CREATE OR REPLACE TABLE `birdwatch2025.gold_mock.pipeline_log` (
    run_id              INT64,
    run_date            DATE        NOT NULL,
    gcs_prefix          STRING,
    data_date           DATE,
    status              STRING,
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


-- ══════════════════════════════════════════════════════════════════════════════
-- SAMPLE DATA
-- Participants:
--   PARTICIPANT_AI_001  apiEarnedIn  → creator_type = 'AI'
--   PARTICIPANT_AI_002  apiEarnedIn  → creator_type = 'AI'
--   PARTICIPANT_HU_001  earnedIn     → creator_type = 'Human'
--   PARTICIPANT_HU_002  earnedIn     → creator_type = 'Human'
--   PARTICIPANT_HU_003  newUser → earnedIn (SCD2 change 2026-03-15)
--   PARTICIPANT_HU_004  earnedIn → earnedOut (SCD2 change 2026-04-01)
--   PARTICIPANT_HU_005  earnedIn     → creator_type = 'Human'
-- ══════════════════════════════════════════════════════════════════════════════

-- ── dim_users (9 rows — 7 unique participants, 2 with SCD2 history) ──────────

INSERT INTO `birdwatch2025.gold_mock.dim_users`
SELECT
  1                                                           AS user_sk,
  'PARTICIPANT_AI_001'                                        AS participant_id,
  'apiEarnedIn'                                               AS enrollment_state,
  0                                                           AS successful_rating_needed_to_earn_in,
  UNIX_MILLIS(TIMESTAMP '2026-01-15 10:00:00 UTC')            AS timestamp_of_last_state_change,
  TIMESTAMP '2026-01-15 10:00:00 UTC'                         AS last_state_changed_at,
  NULL                                                        AS timestamp_of_last_earn_out,
  NULL                                                        AS last_earn_out_at,
  'API'                                                       AS modeling_population,
  0                                                           AS modeling_group,
  0                                                           AS number_of_times_earned_out,
  'aabbccddeeff00112233445566778801'                          AS row_hash,
  DATE '2026-01-15'                                           AS valid_from,
  NULL                                                        AS valid_to,
  TRUE                                                        AS is_current,
  FALSE                                                       AS is_deleted,
  CAST(NULL AS DATE)                                          AS deleted_detected_at,
  TIMESTAMP '2026-07-02 08:00:00 UTC'                         AS dw_created_at,
  TIMESTAMP '2026-07-02 08:00:00 UTC'                         AS dw_updated_at

UNION ALL SELECT  -- PARTICIPANT_HU_001: earnedIn since Jan 20
  2, 'PARTICIPANT_HU_001', 'earnedIn', 5,
  UNIX_MILLIS(TIMESTAMP '2026-01-20 14:00:00 UTC'), TIMESTAMP '2026-01-20 14:00:00 UTC',
  NULL, NULL, 'CORE', 1, 0,
  'aabbccddeeff00112233445566778802',
  DATE '2026-01-20', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_002: earnedIn since Feb 1
  3, 'PARTICIPANT_HU_002', 'earnedIn', 5,
  UNIX_MILLIS(TIMESTAMP '2026-02-01 09:00:00 UTC'), TIMESTAMP '2026-02-01 09:00:00 UTC',
  NULL, NULL, 'CORE', 1, 0,
  'aabbccddeeff00112233445566778803',
  DATE '2026-02-01', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_003: was newUser (version 1 — closed 2026-03-14)
  4, 'PARTICIPANT_HU_003', 'newUser', 5,
  UNIX_MILLIS(TIMESTAMP '2026-01-10 08:00:00 UTC'), TIMESTAMP '2026-01-10 08:00:00 UTC',
  NULL, NULL, 'CORE', 1, 0,
  'aabbccddeeff00112233445566778804',
  DATE '2026-01-10', DATE '2026-03-14', FALSE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_003: now earnedIn (version 2 — current)
  5, 'PARTICIPANT_HU_003', 'earnedIn', 5,
  UNIX_MILLIS(TIMESTAMP '2026-03-15 11:00:00 UTC'), TIMESTAMP '2026-03-15 11:00:00 UTC',
  NULL, NULL, 'CORE', 1, 0,
  'aabbccddeeff00112233445566778805',
  DATE '2026-03-15', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_004: was earnedIn (version 1 — closed 2026-03-31)
  6, 'PARTICIPANT_HU_004', 'earnedIn', 5,
  UNIX_MILLIS(TIMESTAMP '2026-01-05 08:00:00 UTC'), TIMESTAMP '2026-01-05 08:00:00 UTC',
  NULL, NULL, 'CORE', 2, 0,
  'aabbccddeeff00112233445566778806',
  DATE '2026-01-05', DATE '2026-03-31', FALSE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_004: now earnedOut (version 2 — current)
  7, 'PARTICIPANT_HU_004', 'earnedOut', 5,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 16:00:00 UTC'), TIMESTAMP '2026-04-01 16:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-04-01 16:00:00 UTC'), TIMESTAMP '2026-04-01 16:00:00 UTC',
  'CORE', 2, 1,
  'aabbccddeeff00112233445566778807',
  DATE '2026-04-01', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_AI_002: apiEarnedIn since Feb 10
  8, 'PARTICIPANT_AI_002', 'apiEarnedIn', 0,
  UNIX_MILLIS(TIMESTAMP '2026-02-10 09:00:00 UTC'), TIMESTAMP '2026-02-10 09:00:00 UTC',
  NULL, NULL, 'API', 0, 0,
  'aabbccddeeff00112233445566778808',
  DATE '2026-02-10', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- PARTICIPANT_HU_005: earnedIn (Expansion pool) since Jan 25
  9, 'PARTICIPANT_HU_005', 'earnedIn', 5,
  UNIX_MILLIS(TIMESTAMP '2026-01-25 10:00:00 UTC'), TIMESTAMP '2026-01-25 10:00:00 UTC',
  NULL, NULL, 'EXPANSION', 3, 0,
  'aabbccddeeff00112233445566778809',
  DATE '2026-01-25', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC';


-- ── dim_notes (11 rows — 10 unique notes, note 1007 has 2 versions, note 1010 deleted) ──

-- Column order: note_sk, note_id, author_participant_id, tweet_id,
--   created_at_millis, created_at, classification, believable, harmful, validation_difficulty,
--   misleading_other, misleading_factual_error, misleading_manipulated_media,
--   misleading_outdated_information, misleading_missing_important_context,
--   misleading_unverified_claim_as_fact, misleading_satire,
--   not_misleading_other, not_misleading_factually_correct,
--   not_misleading_outdated_but_not_when_written, not_misleading_clearly_satire,
--   not_misleading_personal_opinion, trustworthy_sources,
--   summary, is_media_note, is_collaborative_note, creator_type, row_hash,
--   valid_from, valid_to, is_current, is_deleted, deleted_detected_at,
--   dw_created_at, dw_updated_at

INSERT INTO `birdwatch2025.gold_mock.dim_notes`
SELECT
  1                                                       AS note_sk,
  1001                                                    AS note_id,
  'PARTICIPANT_AI_001'                                    AS author_participant_id,
  1877000000001                                           AS tweet_id,
  UNIX_MILLIS(TIMESTAMP '2026-01-15 10:30:00 UTC')        AS created_at_millis,
  TIMESTAMP '2026-01-15 10:30:00 UTC'                     AS created_at,
  'MISINFORMED_OR_POTENTIALLY_MISLEADING'                 AS classification,
  'somewhat_believable'                                   AS believable,
  'considerable_harm'                                     AS harmful,
  'easy'                                                  AS validation_difficulty,
  0, 1, 0, 0, 0, 0, 0,   -- misleading flags (factual_error = 1)
  0, 0, 0, 0, 0,          -- not_misleading flags (all 0)
  0                        AS trustworthy_sources,
  'AI-generated note: Peer-reviewed literature does not support this claim about vaccine efficacy rates.' AS summary,
  0                        AS is_media_note,
  0                        AS is_collaborative_note,
  'AI'                     AS creator_type,
  'ccddee00112233445566778899aabb01' AS row_hash,
  DATE '2026-01-15'        AS valid_from,
  NULL                     AS valid_to,
  TRUE                     AS is_current,
  FALSE                    AS is_deleted,
  NULL                     AS deleted_detected_at,
  TIMESTAMP '2026-07-02 08:00:00 UTC' AS dw_created_at,
  TIMESTAMP '2026-07-02 08:00:00 UTC' AS dw_updated_at

UNION ALL SELECT  -- note 1002: Human, NOT_MISLEADING, NMR
  2, 1002, 'PARTICIPANT_HU_001', 1877000000002,
  UNIX_MILLIS(TIMESTAMP '2026-01-20 15:00:00 UTC'), TIMESTAMP '2026-01-20 15:00:00 UTC',
  'NOT_MISLEADING', NULL, NULL, 'easy',
  0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 1,
  'CDC guidelines cited in this post are current as of publication date and accurately sourced.',
  0, 0, 'Human', 'ccddee00112233445566778899aabb02',
  DATE '2026-01-20', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1003: Human, MISLEADING (missing context), CRNH
  3, 1003, 'PARTICIPANT_HU_002', 1877000000003,
  UNIX_MILLIS(TIMESTAMP '2026-02-01 11:00:00 UTC'), TIMESTAMP '2026-02-01 11:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'not_believable', 'significant_harm', 'somewhat_difficult',
  0, 0, 0, 0, 1, 0, 0,
  0, 0, 0, 0, 0, 0,
  'This video clip is heavily edited and omits the speaker\'s immediate retraction made seconds later.',
  1, 0, 'Human', 'ccddee00112233445566778899aabb03',
  DATE '2026-02-01', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1004: Human (PARTICIPANT_HU_003 earned in Mar 15), same tweet as 1001, CRH
  4, 1004, 'PARTICIPANT_HU_003', 1877000000001,
  UNIX_MILLIS(TIMESTAMP '2026-03-16 09:00:00 UTC'), TIMESTAMP '2026-03-16 09:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'somewhat_believable', 'little_harm', 'easy',
  0, 1, 0, 1, 0, 0, 0,
  0, 0, 0, 0, 0, 0,
  'Economic figures cited use 2019 pre-pandemic data; current BLS numbers show a substantially different trend.',
  0, 0, 'Human', 'ccddee00112233445566778899aabb04',
  DATE '2026-03-16', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1005: AI, unverified claim, NMR
  5, 1005, 'PARTICIPANT_AI_002', 1877000000004,
  UNIX_MILLIS(TIMESTAMP '2026-02-10 13:00:00 UTC'), TIMESTAMP '2026-02-10 13:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'not_believable', 'considerable_harm', 'neutral',
  0, 0, 0, 0, 0, 1, 0,
  0, 0, 0, 0, 0, 0,
  'AI-generated note: No credible source confirms this statistic. The cited study has not been peer reviewed.',
  0, 0, 'AI', 'ccddee00112233445566778899aabb05',
  DATE '2026-02-10', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1006: Human, NOT_MISLEADING, CRH
  6, 1006, 'PARTICIPANT_HU_001', 1877000000005,
  UNIX_MILLIS(TIMESTAMP '2026-02-15 10:00:00 UTC'), TIMESTAMP '2026-02-15 10:00:00 UTC',
  'NOT_MISLEADING', NULL, NULL, 'easy',
  0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 1,
  'This accurately reflects the 2025 Nature meta-analysis on mRNA vaccine longevity (DOI: 10.1038/example).',
  0, 0, 'Human', 'ccddee00112233445566778899aabb06',
  DATE '2026-02-15', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1007 version 1 (old): summary updated → closed 2026-04-14
  7, 1007, 'PARTICIPANT_HU_002', 1877000000006,
  UNIX_MILLIS(TIMESTAMP '2026-02-20 14:00:00 UTC'), TIMESTAMP '2026-02-20 14:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'somewhat_believable', 'considerable_harm', 'somewhat_difficult',
  1, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0,
  'Post makes misleading claims about election security (original note text).',
  0, 0, 'Human', 'ccddee00112233445566778899aabb07a',
  DATE '2026-02-20', DATE '2026-04-14', FALSE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1007 version 2 (current): updated summary with citation
  8, 1007, 'PARTICIPANT_HU_002', 1877000000006,
  UNIX_MILLIS(TIMESTAMP '2026-02-20 14:00:00 UTC'), TIMESTAMP '2026-02-20 14:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'somewhat_believable', 'considerable_harm', 'somewhat_difficult',
  0, 0, 0, 0, 1, 0, 0,
  0, 0, 0, 0, 0, 0,
  'Post omits that the primary source study was retracted (Nature, Jan 2026). Retraction notice: doi.org/example.',
  0, 0, 'Human', 'ccddee00112233445566778899aabb07b',
  DATE '2026-04-15', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1008: AI (satire flag), NMR
  9, 1008, 'PARTICIPANT_AI_001', 1877000000007,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 09:00:00 UTC'), TIMESTAMP '2026-03-01 09:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'not_believable', 'little_harm', 'easy',
  0, 0, 0, 0, 0, 0, 1,
  0, 0, 0, 0, 0, 0,
  'AI-generated note: This account is a known parody and the post is satirical, not a factual claim.',
  0, 0, 'AI', 'ccddee00112233445566778899aabb08',
  DATE '2026-03-01', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1009: Human, NOT_MISLEADING (clearly satire), NMR
  10, 1009, 'PARTICIPANT_HU_005', 1877000000005,
  UNIX_MILLIS(TIMESTAMP '2026-03-10 11:00:00 UTC'), TIMESTAMP '2026-03-10 11:00:00 UTC',
  'NOT_MISLEADING', NULL, NULL, 'easy',
  0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 1, 0, 0,
  'This is a verified parody account. The post is intentionally satirical and is not presented as fact.',
  0, 0, 'Human', 'ccddee00112233445566778899aabb09',
  DATE '2026-03-10', NULL, TRUE, FALSE, NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1010: Human, DELETED (no longer in source as of 2026-05-01)
  11, 1010, 'PARTICIPANT_HU_004', 1877000000008,
  UNIX_MILLIS(TIMESTAMP '2026-01-05 12:00:00 UTC'), TIMESTAMP '2026-01-05 12:00:00 UTC',
  'MISINFORMED_OR_POTENTIALLY_MISLEADING', 'believable', 'considerable_harm', 'easy',
  0, 1, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0,
  'Inflation figure cited is incorrect; actual CPI rate per BLS data is 3.2%, not the 8% stated.',
  0, 0, 'Human', 'ccddee00112233445566778899aabb10',
  DATE '2026-01-05', DATE '2026-04-30', FALSE, TRUE, DATE '2026-05-01',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC';


-- ── fact_ratings (25 rows) ────────────────────────────────────────────────────

-- Compact column helper comment:
-- rating_sk, note_id, note_sk, rater_participant_id, rater_user_sk, rating_date_id,
-- created_at_millis, created_at, version,
-- agree, disagree, helpful, not_helpful, helpfulness_level,
-- helpful_other, helpful_informative, helpful_clear, helpful_empathetic,
-- helpful_good_sources, helpful_unique_context, helpful_addresses_claim,
-- helpful_important_context, helpful_unbiased_language,
-- not_helpful_other, not_helpful_incorrect, not_helpful_sources_missing_or_unreliable,
-- not_helpful_opinion_speculation_or_bias, not_helpful_missing_key_points,
-- not_helpful_outdated, not_helpful_hard_to_understand, not_helpful_argumentative_or_biased,
-- not_helpful_off_topic, not_helpful_spam_harassment_or_abuse,
-- not_helpful_irrelevant_sources, not_helpful_opinion_speculation, not_helpful_note_not_needed,
-- rated_on_tweet_id, rating_source_bucketed, suggestion, suggestion_id, dw_created_at

INSERT INTO `birdwatch2025.gold_mock.fact_ratings`

-- ── Note 1001 (AI, tweet 1877000000001) — 5 ratings → eventual CRH ──────────
SELECT  -- rating 1: HU_001, HELPFUL, informative
  1, 1001, 1, 'PARTICIPANT_HU_001', 2, DATE '2026-01-16',
  UNIX_MILLIS(TIMESTAMP '2026-01-16 09:00:00 UTC'), TIMESTAMP '2026-01-16 09:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 0, 0, 0, 1, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', CAST(NULL AS STRING), NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 2: HU_002, HELPFUL, good sources
  2, 1001, 1, 'PARTICIPANT_HU_002', 3, DATE '2026-01-17',
  UNIX_MILLIS(TIMESTAMP '2026-01-17 10:00:00 UTC'), TIMESTAMP '2026-01-17 10:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 1, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 3: HU_003, HELPFUL, informative + addresses claim
  3, 1001, 1, 'PARTICIPANT_HU_003', 5, DATE '2026-01-18',
  UNIX_MILLIS(TIMESTAMP '2026-01-18 11:00:00 UTC'), TIMESTAMP '2026-01-18 11:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 1, 0, 0, 0, 1, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 4: HU_004, HELPFUL, important context
  4, 1001, 1, 'PARTICIPANT_HU_004', 7, DATE '2026-01-17',
  UNIX_MILLIS(TIMESTAMP '2026-01-17 14:00:00 UTC'), TIMESTAMP '2026-01-17 14:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 1, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 5: HU_005, SOMEWHAT_HELPFUL
  5, 1001, 1, 'PARTICIPANT_HU_005', 9, DATE '2026-01-19',
  UNIX_MILLIS(TIMESTAMP '2026-01-19 09:00:00 UTC'), TIMESTAMP '2026-01-19 09:00:00 UTC', 1,
  1, 0, 0, 0, 'SOMEWHAT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1002 (Human, tweet 1877000000002) — 3 ratings → NMR ────────────────
UNION ALL SELECT  -- rating 6: HU_003, HELPFUL
  6, 1002, 2, 'PARTICIPANT_HU_003', 5, DATE '2026-01-21',
  UNIX_MILLIS(TIMESTAMP '2026-01-21 10:00:00 UTC'), TIMESTAMP '2026-01-21 10:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 1, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000002, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 7: HU_004, NOT_HELPFUL, incorrect
  7, 1002, 2, 'PARTICIPANT_HU_004', 7, DATE '2026-01-22',
  UNIX_MILLIS(TIMESTAMP '2026-01-22 11:00:00 UTC'), TIMESTAMP '2026-01-22 11:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000002, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 8: HU_005, NOT_HELPFUL, sources missing
  8, 1002, 2, 'PARTICIPANT_HU_005', 9, DATE '2026-01-23',
  UNIX_MILLIS(TIMESTAMP '2026-01-23 14:00:00 UTC'), TIMESTAMP '2026-01-23 14:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000002, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1003 (Human, tweet 1877000000003) — 4 ratings → CRNH ───────────────
UNION ALL SELECT  -- rating 9: HU_001, NOT_HELPFUL, incorrect
  9, 1003, 3, 'PARTICIPANT_HU_001', 2, DATE '2026-02-03',
  UNIX_MILLIS(TIMESTAMP '2026-02-03 09:00:00 UTC'), TIMESTAMP '2026-02-03 09:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000003, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 10: HU_002, NOT_HELPFUL, missing key points
  10, 1003, 3, 'PARTICIPANT_HU_002', 3, DATE '2026-02-04',
  UNIX_MILLIS(TIMESTAMP '2026-02-04 10:00:00 UTC'), TIMESTAMP '2026-02-04 10:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000003, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 11: HU_004, NOT_HELPFUL, opinion/bias
  11, 1003, 3, 'PARTICIPANT_HU_004', 7, DATE '2026-02-05',
  UNIX_MILLIS(TIMESTAMP '2026-02-05 11:00:00 UTC'), TIMESTAMP '2026-02-05 11:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000003, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 12: HU_005, SOMEWHAT_HELPFUL
  12, 1003, 3, 'PARTICIPANT_HU_005', 9, DATE '2026-02-06',
  UNIX_MILLIS(TIMESTAMP '2026-02-06 12:00:00 UTC'), TIMESTAMP '2026-02-06 12:00:00 UTC', 1,
  1, 0, 0, 0, 'SOMEWHAT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000003, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1004 (Human, tweet 1877000000001) — 4 ratings → CRH ────────────────
UNION ALL SELECT  -- rating 13: HU_001, HELPFUL, informative + addresses claim
  13, 1004, 4, 'PARTICIPANT_HU_001', 2, DATE '2026-03-17',
  UNIX_MILLIS(TIMESTAMP '2026-03-17 09:00:00 UTC'), TIMESTAMP '2026-03-17 09:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 0, 0, 1, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 14: HU_002, HELPFUL, good sources
  14, 1004, 4, 'PARTICIPANT_HU_002', 3, DATE '2026-03-18',
  UNIX_MILLIS(TIMESTAMP '2026-03-18 10:00:00 UTC'), TIMESTAMP '2026-03-18 10:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 0, 0, 1, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 15: HU_003, HELPFUL, clear
  15, 1004, 4, 'PARTICIPANT_HU_003', 5, DATE '2026-03-19',
  UNIX_MILLIS(TIMESTAMP '2026-03-19 11:00:00 UTC'), TIMESTAMP '2026-03-19 11:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 1, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 16: HU_005, HELPFUL, informative
  16, 1004, 4, 'PARTICIPANT_HU_005', 9, DATE '2026-03-20',
  UNIX_MILLIS(TIMESTAMP '2026-03-20 09:00:00 UTC'), TIMESTAMP '2026-03-20 09:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000001, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1005 (AI, tweet 1877000000004) — 3 ratings → NMR ───────────────────
UNION ALL SELECT  -- rating 17: HU_002, HELPFUL
  17, 1005, 5, 'PARTICIPANT_HU_002', 3, DATE '2026-02-12',
  UNIX_MILLIS(TIMESTAMP '2026-02-12 10:00:00 UTC'), TIMESTAMP '2026-02-12 10:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000004, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 18: HU_004, NOT_HELPFUL, incorrect
  18, 1005, 5, 'PARTICIPANT_HU_004', 7, DATE '2026-02-13',
  UNIX_MILLIS(TIMESTAMP '2026-02-13 11:00:00 UTC'), TIMESTAMP '2026-02-13 11:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000004, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 19: HU_001, SOMEWHAT_HELPFUL
  19, 1005, 5, 'PARTICIPANT_HU_001', 2, DATE '2026-02-14',
  UNIX_MILLIS(TIMESTAMP '2026-02-14 09:00:00 UTC'), TIMESTAMP '2026-02-14 09:00:00 UTC', 1,
  1, 0, 0, 0, 'SOMEWHAT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000004, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1006 (Human, tweet 1877000000005) — 4 ratings → CRH ────────────────
UNION ALL SELECT  -- rating 20: HU_002, HELPFUL, informative + good sources
  20, 1006, 6, 'PARTICIPANT_HU_002', 3, DATE '2026-02-17',
  UNIX_MILLIS(TIMESTAMP '2026-02-17 09:00:00 UTC'), TIMESTAMP '2026-02-17 09:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 1, 0, 0, 1, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000005, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 21: HU_003, HELPFUL, clear
  21, 1006, 6, 'PARTICIPANT_HU_003', 5, DATE '2026-02-18',
  UNIX_MILLIS(TIMESTAMP '2026-02-18 10:00:00 UTC'), TIMESTAMP '2026-02-18 10:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 1, 0, 0, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000005, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 22: HU_004, HELPFUL, important context
  22, 1006, 6, 'PARTICIPANT_HU_004', 7, DATE '2026-02-19',
  UNIX_MILLIS(TIMESTAMP '2026-02-19 11:00:00 UTC'), TIMESTAMP '2026-02-19 11:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 1, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000005, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 23: HU_005, HELPFUL, good sources
  23, 1006, 6, 'PARTICIPANT_HU_005', 9, DATE '2026-02-20',
  UNIX_MILLIS(TIMESTAMP '2026-02-20 09:00:00 UTC'), TIMESTAMP '2026-02-20 09:00:00 UTC', 1,
  1, 0, 1, 0, 'HELPFUL',
  0, 0, 0, 0, 1, 0, 0, 0, 0,
  0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000005, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

-- ── Note 1007 (Human, tweet 1877000000006) — 2 ratings → CRNH ───────────────
UNION ALL SELECT  -- rating 24: HU_001, NOT_HELPFUL, incorrect
  24, 1007, 8, 'PARTICIPANT_HU_001', 2, DATE '2026-02-22',
  UNIX_MILLIS(TIMESTAMP '2026-02-22 10:00:00 UTC'), TIMESTAMP '2026-02-22 10:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000006, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- rating 25: HU_005, NOT_HELPFUL, sources missing
  25, 1007, 8, 'PARTICIPANT_HU_005', 9, DATE '2026-02-23',
  UNIX_MILLIS(TIMESTAMP '2026-02-23 11:00:00 UTC'), TIMESTAMP '2026-02-23 11:00:00 UTC', 1,
  0, 1, 0, 1, 'NOT_HELPFUL',
  0, 0, 0, 0, 0, 0, 0, 0, 0,
  0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
  1877000000006, 'TIMELINE_DEFAULT', NULL, NULL, TIMESTAMP '2026-07-02 08:00:00 UTC';


-- ── fact_note_status_snapshots (15 rows) ─────────────────────────────────────
-- Two snapshots per note that changed status (NMR → CRH or NMR → CRNH)
-- One snapshot per note that stayed NMR, plus one for the deleted note

-- Columns: status_snapshot_sk, note_id, note_sk, note_author_participant_id, author_user_sk,
--   snapshot_date_id,
--   note_created_at_millis, note_created_at,
--   timestamp_millis_of_first_non_nmr_status, first_non_nmr_status_at, first_non_nmr_status,
--   timestamp_millis_of_current_status, current_status_changed_at, current_status,
--   timestamp_millis_of_latest_non_nmr_status, latest_non_nmr_status_at, most_recent_non_nmr_status,
--   timestamp_millis_of_status_lock, status_locked_at, locked_status,
--   timestamp_millis_of_retro_lock, retro_locked_at,
--   current_core_status, current_expansion_status, current_group_status, current_decided_by,
--   current_modeling_group,
--   timestamp_millis_of_most_recent_status_change, most_recent_status_changed_at,
--   timestamp_millis_of_nmr_due_to_min_stable_crh_time,
--   current_multi_group_status, current_modeling_multi_group,
--   timestamp_minute_of_final_scoring_output,
--   timestamp_millis_of_first_nmr_due_to_min_stable_crh_time,
--   dw_created_at

INSERT INTO `birdwatch2025.gold_mock.fact_note_status_snapshots`

-- note 1001 snapshot 1: NMR (2026-02-01 scoring run)
SELECT
  1, 1001, 1, 'PARTICIPANT_AI_001', 1, DATE '2026-02-01',
  UNIX_MILLIS(TIMESTAMP '2026-01-15 10:30:00 UTC'), TIMESTAMP '2026-01-15 10:30:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-02-01 08:00:00 UTC'), TIMESTAMP '2026-02-01 08:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, CAST(NULL AS TIMESTAMP), CAST(NULL AS STRING),
  NULL, CAST(NULL AS TIMESTAMP),
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-02-01 08:00:00 UTC'), TIMESTAMP '2026-02-01 08:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29498880,  -- 2026-02-01 08:00 UTC in minutes since epoch
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1001 snapshot 2: CRH (2026-03-01 scoring run)
  2, 1001, 1, 'PARTICIPANT_AI_001', 1, DATE '2026-03-01',
  UNIX_MILLIS(TIMESTAMP '2026-01-15 10:30:00 UTC'), TIMESTAMP '2026-01-15 10:30:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-03-01 08:00:00 UTC'), TIMESTAMP '2026-03-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-03-01 08:00:00 UTC'), TIMESTAMP '2026-03-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-03-01 08:00:00 UTC'), TIMESTAMP '2026-03-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  NULL, NULL, NULL,
  NULL, NULL,
  'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CORE_AND_EXPANSION_AGREE', 1,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 08:00:00 UTC'), TIMESTAMP '2026-03-01 08:00:00 UTC',
  NULL, 'CURRENTLY_RATED_HELPFUL', 1,
  29539200,  -- 2026-03-01 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1002: NMR only (2026-02-15 scoring run)
  3, 1002, 2, 'PARTICIPANT_HU_001', 2, DATE '2026-02-15',
  UNIX_MILLIS(TIMESTAMP '2026-01-20 15:00:00 UTC'), TIMESTAMP '2026-01-20 15:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-02-15 08:00:00 UTC'), TIMESTAMP '2026-02-15 08:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-02-15 08:00:00 UTC'), TIMESTAMP '2026-02-15 08:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29519040,  -- 2026-02-15 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1003 snapshot 1: NMR (2026-03-01)
  4, 1003, 3, 'PARTICIPANT_HU_002', 3, DATE '2026-03-01',
  UNIX_MILLIS(TIMESTAMP '2026-02-01 11:00:00 UTC'), TIMESTAMP '2026-02-01 11:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 10:00:00 UTC'), TIMESTAMP '2026-03-01 10:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 10:00:00 UTC'), TIMESTAMP '2026-03-01 10:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29539320,  -- 2026-03-01 10:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1003 snapshot 2: CRNH (2026-04-01)
  5, 1003, 3, 'PARTICIPANT_HU_002', 3, DATE '2026-04-01',
  UNIX_MILLIS(TIMESTAMP '2026-02-01 11:00:00 UTC'), TIMESTAMP '2026-02-01 11:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-04-01 08:00:00 UTC'), TIMESTAMP '2026-04-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-04-01 08:00:00 UTC'), TIMESTAMP '2026-04-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-04-01 08:00:00 UTC'), TIMESTAMP '2026-04-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  NULL, NULL, NULL,
  NULL, NULL,
  'CURRENTLY_RATED_NOT_HELPFUL', 'CURRENTLY_RATED_NOT_HELPFUL', 'CURRENTLY_RATED_NOT_HELPFUL', 'CORE_AND_EXPANSION_AGREE', 1,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 08:00:00 UTC'), TIMESTAMP '2026-04-01 08:00:00 UTC',
  NULL, 'CURRENTLY_RATED_NOT_HELPFUL', 1,
  29582400,  -- 2026-04-01 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1004 snapshot 1: NMR (2026-04-01, 10:00)
  6, 1004, 4, 'PARTICIPANT_HU_003', 5, DATE '2026-04-01',
  UNIX_MILLIS(TIMESTAMP '2026-03-16 09:00:00 UTC'), TIMESTAMP '2026-03-16 09:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 10:00:00 UTC'), TIMESTAMP '2026-04-01 10:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 10:00:00 UTC'), TIMESTAMP '2026-04-01 10:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29582520,  -- 2026-04-01 10:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1004 snapshot 2: CRH (2026-05-01)
  7, 1004, 4, 'PARTICIPANT_HU_003', 5, DATE '2026-05-01',
  UNIX_MILLIS(TIMESTAMP '2026-03-16 09:00:00 UTC'), TIMESTAMP '2026-03-16 09:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-05-01 08:00:00 UTC'), TIMESTAMP '2026-05-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-05-01 08:00:00 UTC'), TIMESTAMP '2026-05-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-05-01 08:00:00 UTC'), TIMESTAMP '2026-05-01 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  NULL, NULL, NULL,
  NULL, NULL,
  'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CORE_AND_EXPANSION_AGREE', 1,
  UNIX_MILLIS(TIMESTAMP '2026-05-01 08:00:00 UTC'), TIMESTAMP '2026-05-01 08:00:00 UTC',
  NULL, 'CURRENTLY_RATED_HELPFUL', 1,
  29625600,  -- 2026-05-01 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1005: NMR only (2026-03-01, 12:00)
  8, 1005, 5, 'PARTICIPANT_AI_002', 8, DATE '2026-03-01',
  UNIX_MILLIS(TIMESTAMP '2026-02-10 13:00:00 UTC'), TIMESTAMP '2026-02-10 13:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 12:00:00 UTC'), TIMESTAMP '2026-03-01 12:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 0,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 12:00:00 UTC'), TIMESTAMP '2026-03-01 12:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 0,
  29539440,  -- 2026-03-01 12:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1006 snapshot 1: NMR (2026-03-01, 14:00)
  9, 1006, 6, 'PARTICIPANT_HU_001', 2, DATE '2026-03-01',
  UNIX_MILLIS(TIMESTAMP '2026-02-15 10:00:00 UTC'), TIMESTAMP '2026-02-15 10:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 14:00:00 UTC'), TIMESTAMP '2026-03-01 14:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-03-01 14:00:00 UTC'), TIMESTAMP '2026-03-01 14:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29539560,  -- 2026-03-01 14:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1006 snapshot 2: CRH (2026-04-15)
  10, 1006, 6, 'PARTICIPANT_HU_001', 2, DATE '2026-04-15',
  UNIX_MILLIS(TIMESTAMP '2026-02-15 10:00:00 UTC'), TIMESTAMP '2026-02-15 10:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-04-15 08:00:00 UTC'), TIMESTAMP '2026-04-15 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-04-15 08:00:00 UTC'), TIMESTAMP '2026-04-15 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-04-15 08:00:00 UTC'), TIMESTAMP '2026-04-15 08:00:00 UTC', 'CURRENTLY_RATED_HELPFUL',
  NULL, NULL, NULL,
  NULL, NULL,
  'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CURRENTLY_RATED_HELPFUL', 'CORE_AND_EXPANSION_AGREE', 1,
  UNIX_MILLIS(TIMESTAMP '2026-04-15 08:00:00 UTC'), TIMESTAMP '2026-04-15 08:00:00 UTC',
  NULL, 'CURRENTLY_RATED_HELPFUL', 1,
  29602560,  -- 2026-04-15 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1007 snapshot 1: NMR, references OLD note_sk=7 (pre-update)
  11, 1007, 7, 'PARTICIPANT_HU_002', 3, DATE '2026-03-15',
  UNIX_MILLIS(TIMESTAMP '2026-02-20 14:00:00 UTC'), TIMESTAMP '2026-02-20 14:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-03-15 08:00:00 UTC'), TIMESTAMP '2026-03-15 08:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 1,
  UNIX_MILLIS(TIMESTAMP '2026-03-15 08:00:00 UTC'), TIMESTAMP '2026-03-15 08:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 1,
  29559360,  -- 2026-03-15 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1007 snapshot 2: CRNH, references NEW note_sk=8 (post-update)
  12, 1007, 8, 'PARTICIPANT_HU_002', 3, DATE '2026-06-01',
  UNIX_MILLIS(TIMESTAMP '2026-02-20 14:00:00 UTC'), TIMESTAMP '2026-02-20 14:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-06-01 08:00:00 UTC'), TIMESTAMP '2026-06-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-06-01 08:00:00 UTC'), TIMESTAMP '2026-06-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  UNIX_MILLIS(TIMESTAMP '2026-06-01 08:00:00 UTC'), TIMESTAMP '2026-06-01 08:00:00 UTC', 'CURRENTLY_RATED_NOT_HELPFUL',
  NULL, NULL, NULL,
  NULL, NULL,
  'CURRENTLY_RATED_NOT_HELPFUL', 'CURRENTLY_RATED_NOT_HELPFUL', 'CURRENTLY_RATED_NOT_HELPFUL', 'CORE_AND_EXPANSION_AGREE', 1,
  UNIX_MILLIS(TIMESTAMP '2026-06-01 08:00:00 UTC'), TIMESTAMP '2026-06-01 08:00:00 UTC',
  NULL, 'CURRENTLY_RATED_NOT_HELPFUL', 1,
  29670240,  -- 2026-06-01 08:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1008: NMR only (2026-04-01, 16:00)
  13, 1008, 9, 'PARTICIPANT_AI_001', 1, DATE '2026-04-01',
  UNIX_MILLIS(TIMESTAMP '2026-03-01 09:00:00 UTC'), TIMESTAMP '2026-03-01 09:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 16:00:00 UTC'), TIMESTAMP '2026-04-01 16:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 0,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 16:00:00 UTC'), TIMESTAMP '2026-04-01 16:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 0,
  29582880,  -- 2026-04-01 16:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1009: NMR only (2026-04-01, 18:00)
  14, 1009, 10, 'PARTICIPANT_HU_005', 9, DATE '2026-04-01',
  UNIX_MILLIS(TIMESTAMP '2026-03-10 11:00:00 UTC'), TIMESTAMP '2026-03-10 11:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 18:00:00 UTC'), TIMESTAMP '2026-04-01 18:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 3,
  UNIX_MILLIS(TIMESTAMP '2026-04-01 18:00:00 UTC'), TIMESTAMP '2026-04-01 18:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 3,
  29583000,  -- 2026-04-01 18:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT  -- note 1010 (deleted): last known snapshot before deletion (2026-02-15)
  15, 1010, 11, 'PARTICIPANT_HU_004', 7, DATE '2026-02-15',
  UNIX_MILLIS(TIMESTAMP '2026-01-05 12:00:00 UTC'), TIMESTAMP '2026-01-05 12:00:00 UTC',
  NULL, NULL, NULL,
  UNIX_MILLIS(TIMESTAMP '2026-02-15 10:00:00 UTC'), TIMESTAMP '2026-02-15 10:00:00 UTC', 'NEEDS_MORE_RATINGS',
  NULL, NULL, NULL,
  NULL, NULL, NULL,
  NULL, NULL,
  'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 'NEEDS_MORE_RATINGS', 2,
  UNIX_MILLIS(TIMESTAMP '2026-02-15 10:00:00 UTC'), TIMESTAMP '2026-02-15 10:00:00 UTC',
  NULL, 'NEEDS_MORE_RATINGS', 2,
  29519160,  -- 2026-02-15 10:00 UTC in minutes
  NULL,
  TIMESTAMP '2026-07-02 08:00:00 UTC';


-- ── fact_note_requests (6 rows — tweets that have note requests) ──────────────

INSERT INTO `birdwatch2025.gold_mock.fact_note_requests`
SELECT
  1877000000001                                               AS tweet_id,
  UNIX_MILLIS(TIMESTAMP '2026-01-14 06:00:00 UTC')            AS note_request_feed_eligible_at_millis,
  TIMESTAMP '2026-01-14 06:00:00 UTC'                         AS note_request_feed_eligible_at,
  UNIX_MILLIS(TIMESTAMP '2026-01-14 08:00:00 UTC')            AS api_small_feed_eligible_at_millis,
  TIMESTAMP '2026-01-14 08:00:00 UTC'                         AS api_small_feed_eligible_at,
  UNIX_MILLIS(TIMESTAMP '2026-01-14 12:00:00 UTC')            AS api_large_feed_eligible_at_millis,
  TIMESTAMP '2026-01-14 12:00:00 UTC'                         AS api_large_feed_eligible_at,
  UNIX_MILLIS(TIMESTAMP '2026-01-15 00:00:00 UTC')            AS api_xl_feed_eligible_at_millis,
  TIMESTAMP '2026-01-15 00:00:00 UTC'                         AS api_xl_feed_eligible_at,
  '["https://en.wikipedia.org/wiki/COVID-19_vaccine"]'        AS source_links,
  '[]'                                                        AS suggestions,
  TIMESTAMP '2026-07-02 08:00:00 UTC'                         AS dw_created_at,
  TIMESTAMP '2026-07-02 08:00:00 UTC'                         AS dw_updated_at

UNION ALL SELECT
  1877000000002,
  UNIX_MILLIS(TIMESTAMP '2026-01-19 06:00:00 UTC'), TIMESTAMP '2026-01-19 06:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-01-19 08:00:00 UTC'), TIMESTAMP '2026-01-19 08:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-01-19 12:00:00 UTC'), TIMESTAMP '2026-01-19 12:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-01-20 00:00:00 UTC'), TIMESTAMP '2026-01-20 00:00:00 UTC',
  '[]', '[]',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT
  1877000000003,
  UNIX_MILLIS(TIMESTAMP '2026-01-31 06:00:00 UTC'), TIMESTAMP '2026-01-31 06:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-01-31 08:00:00 UTC'), TIMESTAMP '2026-01-31 08:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-01-31 12:00:00 UTC'), TIMESTAMP '2026-01-31 12:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-01 00:00:00 UTC'), TIMESTAMP '2026-02-01 00:00:00 UTC',
  '["https://www.reuters.com/fact-check/example"]', '[]',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT
  1877000000004,
  UNIX_MILLIS(TIMESTAMP '2026-02-09 06:00:00 UTC'), TIMESTAMP '2026-02-09 06:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-09 08:00:00 UTC'), TIMESTAMP '2026-02-09 08:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-09 12:00:00 UTC'), TIMESTAMP '2026-02-09 12:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-10 00:00:00 UTC'), TIMESTAMP '2026-02-10 00:00:00 UTC',
  '[]', '[]',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT
  1877000000005,
  UNIX_MILLIS(TIMESTAMP '2026-02-14 06:00:00 UTC'), TIMESTAMP '2026-02-14 06:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-14 08:00:00 UTC'), TIMESTAMP '2026-02-14 08:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-14 12:00:00 UTC'), TIMESTAMP '2026-02-14 12:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-15 00:00:00 UTC'), TIMESTAMP '2026-02-15 00:00:00 UTC',
  '["https://www.nature.com/articles/example"]', '[]',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC'

UNION ALL SELECT
  1877000000006,
  UNIX_MILLIS(TIMESTAMP '2026-02-19 06:00:00 UTC'), TIMESTAMP '2026-02-19 06:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-19 08:00:00 UTC'), TIMESTAMP '2026-02-19 08:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-19 12:00:00 UTC'), TIMESTAMP '2026-02-19 12:00:00 UTC',
  UNIX_MILLIS(TIMESTAMP '2026-02-20 00:00:00 UTC'), TIMESTAMP '2026-02-20 00:00:00 UTC',
  '[]', '[]',
  TIMESTAMP '2026-07-02 08:00:00 UTC', TIMESTAMP '2026-07-02 08:00:00 UTC';


-- ── pipeline_log (2 rows) ─────────────────────────────────────────────────────

INSERT INTO `birdwatch2025.gold_mock.pipeline_log`
SELECT
  1                                           AS run_id,
  DATE '2026-06-25'                           AS run_date,
  '0625-0622-'                                AS gcs_prefix,
  DATE '2026-06-22'                           AS data_date,
  'SUCCESS'                                   AS status,
  12400                                       AS notes_rows,
  198000                                      AS ratings_rows,
  11200                                       AS status_history_rows,
  8900                                        AS users_rows,
  3100                                        AS requests_rows,
  CAST(NULL AS STRING)                        AS error_message,
  TIMESTAMP '2026-06-25 08:02:11 UTC'         AS started_at,
  TIMESTAMP '2026-06-25 08:14:37 UTC'         AS completed_at

UNION ALL SELECT
  2, DATE '2026-06-26', '0626-0623-', DATE '2026-06-23',
  'SUCCESS', 12430, 199400, 11230, 8920, 3120, NULL,
  TIMESTAMP '2026-06-26 08:01:58 UTC', TIMESTAMP '2026-06-26 08:13:22 UTC';


-- ══════════════════════════════════════════════════════════════════════════════
-- BI VIEWS — identical logic to birdwatch2025.gold; point at gold_mock tables
-- Re-point your Power BI semantic model to gold_mock.v_* during development,
-- then switch the dataset reference to gold when the pipeline is live.
-- ══════════════════════════════════════════════════════════════════════════════

-- Current scoring status per note (latest snapshot per note_id)
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_current_note_status` AS
SELECT s.*
FROM `birdwatch2025.gold_mock.fact_note_status_snapshots` s
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY s.note_id
    ORDER BY s.timestamp_minute_of_final_scoring_output DESC
) = 1;

-- Weekly note creation counts by creator_type (AI vs Human)
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_weekly_note_counts` AS
SELECT
    EXTRACT(YEAR FROM created_at)                       AS yr,
    EXTRACT(WEEK FROM created_at)                       AS wk,
    DATE_TRUNC(DATE(created_at), WEEK(MONDAY))          AS week_start,
    creator_type,
    COUNT(*)                                            AS note_count
FROM `birdwatch2025.gold_mock.dim_notes`
WHERE is_current = TRUE
GROUP BY yr, wk, week_start, creator_type
ORDER BY week_start, creator_type;

-- Publication funnel: notes written → rated → CRH / CRNH / NMR
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_publication_funnel` AS
SELECT
    COUNT(DISTINCT n.note_id)                                                               AS total_notes_written,
    COUNT(DISTINCT r.note_id)                                                               AS total_notes_rated,
    COUNT(DISTINCT IF(s.current_status = 'CURRENTLY_RATED_HELPFUL', s.note_id, NULL))      AS total_notes_crh,
    COUNT(DISTINCT IF(s.current_status = 'CURRENTLY_RATED_NOT_HELPFUL', s.note_id, NULL))  AS total_notes_crnh,
    COUNT(DISTINCT IF(s.current_status = 'NEEDS_MORE_RATINGS', s.note_id, NULL))           AS total_notes_nmr
FROM `birdwatch2025.gold_mock.dim_notes` n
LEFT JOIN `birdwatch2025.gold_mock.fact_ratings` r
    ON n.note_id = r.note_id
LEFT JOIN `birdwatch2025.gold_mock.v_current_note_status` s
    ON n.note_id = s.note_id
WHERE n.is_current = TRUE;

-- Rater lifecycle: full SCD2 enrollment history per user
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_rater_lifecycle` AS
SELECT
    participant_id,
    enrollment_state                AS to_state,
    valid_from                      AS changed_date,
    valid_to                        AS effective_until,
    modeling_population,
    modeling_group,
    number_of_times_earned_out,
    is_deleted,
    is_current
FROM `birdwatch2025.gold_mock.dim_users`
ORDER BY participant_id, valid_from;

-- Top tweets by note volume (current notes only)
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_top_tweets_by_notes` AS
SELECT
    tweet_id,
    COUNT(*)                                    AS note_count,
    COUNTIF(creator_type = 'AI')                AS ai_note_count,
    COUNTIF(creator_type = 'Human')             AS human_note_count
FROM `birdwatch2025.gold_mock.dim_notes`
WHERE is_current = TRUE
GROUP BY tweet_id
ORDER BY note_count DESC;

-- Contributor score panel: helpful ratings received per note author per day
CREATE OR REPLACE VIEW `birdwatch2025.gold_mock.v_contributor_score_panel` AS
SELECT
    n.author_participant_id,
    u.enrollment_state,
    DATE(r.created_at)                              AS rating_date,
    COUNT(*)                                        AS ratings_received,
    COUNTIF(r.helpfulness_level = 'HELPFUL')        AS helpful_count,
    COUNTIF(r.helpfulness_level = 'NOT_HELPFUL')    AS not_helpful_count
FROM `birdwatch2025.gold_mock.fact_ratings` r
JOIN `birdwatch2025.gold_mock.dim_notes` n
    ON r.note_id = n.note_id AND n.is_current = TRUE
LEFT JOIN `birdwatch2025.gold_mock.dim_users` u
    ON n.author_participant_id = u.participant_id AND u.is_current = TRUE
GROUP BY n.author_participant_id, u.enrollment_state, rating_date
ORDER BY n.author_participant_id, rating_date;
