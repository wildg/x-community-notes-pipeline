-- Silver layer: cleaned, deduplicated, typed transforms over a single Bronze partition
-- Type casting, snake_case renaming, and creator_type derivation happen here
--
-- Each transform is defined ONCE as a table function (TVF) taking the snapshot
-- date. Two consumers:
--   1. The pipeline materializes `silver.wrk_<name>` tables per run by calling
--      the TVF with a literal date (see services/.../silver.py). TVFs are inlined
--      by BigQuery, so a literal argument prunes to a single Bronze partition.
--   2. Convenience views (silver.notes etc.) call the TVF with MAX(_data_date)
--      for ad-hoc "latest snapshot" exploration. NOTE: the MAX() subquery is a
--      dynamic filter and does NOT prune partitions — these views scan the full
--      Bronze table and must never be used by the pipeline or by BI tools.
--
-- Run: bq mk --dataset birdwatch2025:silver

-- ---------------------------------------------------------------------------
-- notes
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TABLE FUNCTION `birdwatch2025.silver.notes_at`(snapshot_date DATE) AS (
    WITH deduped AS (
        SELECT
            CAST(noteId AS INT64)                                   AS note_id,
            noteAuthorParticipantId                                 AS author_participant_id,
            CAST(createdAtMillis AS INT64)                          AS created_at_millis,
            TIMESTAMP_MILLIS(CAST(createdAtMillis AS INT64))        AS created_at,
            CAST(tweetId AS INT64)                                  AS tweet_id,
            classification,
            believable,
            harmful,
            validationDifficulty                                    AS validation_difficulty,
            SAFE_CAST(misleadingOther AS INT64)                     AS misleading_other,
            SAFE_CAST(misleadingFactualError AS INT64)              AS misleading_factual_error,
            SAFE_CAST(misleadingManipulatedMedia AS INT64)          AS misleading_manipulated_media,
            SAFE_CAST(misleadingOutdatedInformation AS INT64)       AS misleading_outdated_information,
            SAFE_CAST(misleadingMissingImportantContext AS INT64)   AS misleading_missing_important_context,
            SAFE_CAST(misleadingUnverifiedClaimAsFact AS INT64)     AS misleading_unverified_claim_as_fact,
            SAFE_CAST(misleadingSatire AS INT64)                    AS misleading_satire,
            SAFE_CAST(notMisleadingOther AS INT64)                  AS not_misleading_other,
            SAFE_CAST(notMisleadingFactuallyCorrect AS INT64)       AS not_misleading_factually_correct,
            SAFE_CAST(notMisleadingOutdatedButNotWhenWritten AS INT64) AS not_misleading_outdated_but_not_when_written,
            SAFE_CAST(notMisleadingClearlySatire AS INT64)          AS not_misleading_clearly_satire,
            SAFE_CAST(notMisleadingPersonalOpinion AS INT64)        AS not_misleading_personal_opinion,
            SAFE_CAST(trustworthySources AS INT64)                  AS trustworthy_sources,
            summary,
            SAFE_CAST(isMediaNote AS INT64)                         AS is_media_note,
            SAFE_CAST(isCollaborativeNote AS INT64)                 AS is_collaborative_note,
            _data_date,
            _gcs_prefix,
            ROW_NUMBER() OVER (
                PARTITION BY noteId
                ORDER BY SAFE_CAST(createdAtMillis AS INT64) DESC,
                         _source_filename DESC   -- deterministic tie-break across shards
            ) AS rn
        FROM `birdwatch2025.bronze.notes`
        WHERE _data_date = snapshot_date
          AND noteId IS NOT NULL
          AND noteId != ''
    )
    SELECT * EXCEPT (rn)
    FROM deduped
    WHERE rn = 1
);

-- Ad-hoc convenience view (latest snapshot) — full Bronze scan, do not use in the pipeline
CREATE OR REPLACE VIEW `birdwatch2025.silver.notes` AS
SELECT * FROM `birdwatch2025.silver.notes_at`(
    (SELECT MAX(_data_date) FROM `birdwatch2025.bronze.notes`)
);

-- ---------------------------------------------------------------------------
-- user_enrollment
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TABLE FUNCTION `birdwatch2025.silver.user_enrollment_at`(snapshot_date DATE) AS (
    WITH deduped AS (
        SELECT
            participantId                                                   AS participant_id,
            enrollmentState                                                 AS enrollment_state,
            SAFE_CAST(successfulRatingNeededToEarnIn AS INT64)             AS successful_rating_needed_to_earn_in,
            SAFE_CAST(timestampOfLastStateChange AS INT64)                 AS timestamp_of_last_state_change,
            IF(
                timestampOfLastStateChange IS NULL OR timestampOfLastStateChange = '',
                NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampOfLastStateChange AS INT64))
            )                                                               AS last_state_changed_at,
            SAFE_CAST(timestampOfLastEarnOut AS INT64)                     AS timestamp_of_last_earn_out,
            IF(
                timestampOfLastEarnOut = '1' OR timestampOfLastEarnOut IS NULL OR timestampOfLastEarnOut = '',
                NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampOfLastEarnOut AS INT64))
            )                                                               AS last_earn_out_at,
            modelingPopulation                                              AS modeling_population,
            SAFE_CAST(modelingGroup AS INT64)                              AS modeling_group,
            SAFE_CAST(numberOfTimesEarnedOut AS INT64)                     AS number_of_times_earned_out,
            -- creator_type: the critical AI vs Human signal
            CASE
                WHEN enrollmentState = 'apiEarnedIn' THEN 'AI'
                WHEN enrollmentState IS NULL OR enrollmentState = '' THEN 'Unknown'
                ELSE 'Human'
            END                                                             AS creator_type,
            _data_date,
            _gcs_prefix,
            ROW_NUMBER() OVER (
                PARTITION BY participantId
                ORDER BY SAFE_CAST(timestampOfLastStateChange AS INT64) DESC,
                         _source_filename DESC
            ) AS rn
        FROM `birdwatch2025.bronze.user_enrollment`
        WHERE _data_date = snapshot_date
          AND participantId IS NOT NULL
          AND participantId != ''
    )
    SELECT * EXCEPT (rn)
    FROM deduped
    WHERE rn = 1
);

CREATE OR REPLACE VIEW `birdwatch2025.silver.user_enrollment` AS
SELECT * FROM `birdwatch2025.silver.user_enrollment_at`(
    (SELECT MAX(_data_date) FROM `birdwatch2025.bronze.user_enrollment`)
);

-- ---------------------------------------------------------------------------
-- ratings
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TABLE FUNCTION `birdwatch2025.silver.ratings_at`(snapshot_date DATE) AS (
    WITH deduped AS (
        SELECT
            CAST(noteId AS INT64)                                               AS note_id,
            raterParticipantId                                                  AS rater_participant_id,
            CAST(createdAtMillis AS INT64)                                      AS created_at_millis,
            TIMESTAMP_MILLIS(CAST(createdAtMillis AS INT64))                    AS created_at,
            SAFE_CAST(version AS INT64)                                         AS version,
            SAFE_CAST(agree AS INT64)                                           AS agree,
            SAFE_CAST(disagree AS INT64)                                        AS disagree,
            SAFE_CAST(helpful AS INT64)                                         AS helpful,
            SAFE_CAST(notHelpful AS INT64)                                      AS not_helpful,
            helpfulnessLevel                                                    AS helpfulness_level,
            SAFE_CAST(helpfulOther AS INT64)                                    AS helpful_other,
            SAFE_CAST(helpfulInformative AS INT64)                              AS helpful_informative,
            SAFE_CAST(helpfulClear AS INT64)                                    AS helpful_clear,
            SAFE_CAST(helpfulEmpathetic AS INT64)                               AS helpful_empathetic,
            SAFE_CAST(helpfulGoodSources AS INT64)                              AS helpful_good_sources,
            SAFE_CAST(helpfulUniqueContext AS INT64)                            AS helpful_unique_context,
            SAFE_CAST(helpfulAddressesClaim AS INT64)                           AS helpful_addresses_claim,
            SAFE_CAST(helpfulImportantContext AS INT64)                         AS helpful_important_context,
            SAFE_CAST(helpfulUnbiasedLanguage AS INT64)                         AS helpful_unbiased_language,
            SAFE_CAST(notHelpfulOther AS INT64)                                 AS not_helpful_other,
            SAFE_CAST(notHelpfulIncorrect AS INT64)                             AS not_helpful_incorrect,
            SAFE_CAST(notHelpfulSourcesMissingOrUnreliable AS INT64)            AS not_helpful_sources_missing_or_unreliable,
            SAFE_CAST(notHelpfulOpinionSpeculationOrBias AS INT64)              AS not_helpful_opinion_speculation_or_bias,
            SAFE_CAST(notHelpfulMissingKeyPoints AS INT64)                      AS not_helpful_missing_key_points,
            SAFE_CAST(notHelpfulOutdated AS INT64)                              AS not_helpful_outdated,
            SAFE_CAST(notHelpfulHardToUnderstand AS INT64)                      AS not_helpful_hard_to_understand,
            SAFE_CAST(notHelpfulArgumentativeOrBiased AS INT64)                 AS not_helpful_argumentative_or_biased,
            SAFE_CAST(notHelpfulOffTopic AS INT64)                              AS not_helpful_off_topic,
            SAFE_CAST(notHelpfulSpamHarassmentOrAbuse AS INT64)                 AS not_helpful_spam_harassment_or_abuse,
            SAFE_CAST(notHelpfulIrrelevantSources AS INT64)                     AS not_helpful_irrelevant_sources,
            SAFE_CAST(notHelpfulOpinionSpeculation AS INT64)                    AS not_helpful_opinion_speculation,
            SAFE_CAST(notHelpfulNoteNotNeeded AS INT64)                         AS not_helpful_note_not_needed,
            SAFE_CAST(ratedOnTweetId AS INT64)                                  AS rated_on_tweet_id,
            ratingSourceBucketed                                                AS rating_source_bucketed,
            suggestion,
            SAFE_CAST(suggestionId AS INT64)                                    AS suggestion_id,
            _data_date,
            _gcs_prefix,
            ROW_NUMBER() OVER (
                PARTITION BY noteId, raterParticipantId
                ORDER BY SAFE_CAST(createdAtMillis AS INT64) DESC,
                         _source_filename DESC
            ) AS rn
        FROM `birdwatch2025.bronze.ratings`
        WHERE _data_date = snapshot_date
          AND noteId IS NOT NULL AND noteId != ''
          AND raterParticipantId IS NOT NULL AND raterParticipantId != ''
    )
    SELECT * EXCEPT (rn)
    FROM deduped
    WHERE rn = 1
);

CREATE OR REPLACE VIEW `birdwatch2025.silver.ratings` AS
SELECT * FROM `birdwatch2025.silver.ratings_at`(
    (SELECT MAX(_data_date) FROM `birdwatch2025.bronze.ratings`)
);

-- ---------------------------------------------------------------------------
-- note_status_history
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TABLE FUNCTION `birdwatch2025.silver.note_status_history_at`(snapshot_date DATE) AS (
    WITH deduped AS (
        SELECT
            CAST(noteId AS INT64)                                               AS note_id,
            noteAuthorParticipantId                                             AS note_author_participant_id,
            SAFE_CAST(createdAtMillis AS INT64)                                AS created_at_millis,
            IF(createdAtMillis IS NULL OR createdAtMillis = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(createdAtMillis AS INT64)))         AS created_at,
            SAFE_CAST(timestampMillisOfFirstNonNMRStatus AS INT64)             AS timestamp_millis_of_first_non_nmr_status,
            IF(timestampMillisOfFirstNonNMRStatus IS NULL OR timestampMillisOfFirstNonNMRStatus = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfFirstNonNMRStatus AS INT64))) AS first_non_nmr_status_at,
            firstNonNMRStatus                                                   AS first_non_nmr_status,
            SAFE_CAST(timestampMillisOfCurrentStatus AS INT64)                 AS timestamp_millis_of_current_status,
            IF(timestampMillisOfCurrentStatus IS NULL OR timestampMillisOfCurrentStatus = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfCurrentStatus AS INT64))) AS current_status_changed_at,
            currentStatus                                                       AS current_status,
            SAFE_CAST(timestampMillisOfLatestNonNMRStatus AS INT64)            AS timestamp_millis_of_latest_non_nmr_status,
            IF(timestampMillisOfLatestNonNMRStatus IS NULL OR timestampMillisOfLatestNonNMRStatus = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfLatestNonNMRStatus AS INT64))) AS latest_non_nmr_status_at,
            mostRecentNonNMRStatus                                             AS most_recent_non_nmr_status,
            SAFE_CAST(timestampMillisOfStatusLock AS INT64)                    AS timestamp_millis_of_status_lock,
            IF(timestampMillisOfStatusLock IS NULL OR timestampMillisOfStatusLock = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfStatusLock AS INT64))) AS status_locked_at,
            lockedStatus                                                        AS locked_status,
            SAFE_CAST(timestampMillisOfRetroLock AS INT64)                     AS timestamp_millis_of_retro_lock,
            IF(timestampMillisOfRetroLock IS NULL OR timestampMillisOfRetroLock = '', NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfRetroLock AS INT64))) AS retro_locked_at,
            currentCoreStatus                                                   AS current_core_status,
            currentExpansionStatus                                              AS current_expansion_status,
            currentGroupStatus                                                  AS current_group_status,
            currentDecidedBy                                                    AS current_decided_by,
            SAFE_CAST(currentModelingGroup AS INT64)                           AS current_modeling_group,
            SAFE_CAST(timestampMillisOfMostRecentStatusChange AS INT64)        AS timestamp_millis_of_most_recent_status_change,
            IF(timestampMillisOfMostRecentStatusChange IS NULL OR timestampMillisOfMostRecentStatusChange IN ('', '-1'), NULL,
                TIMESTAMP_MILLIS(SAFE_CAST(timestampMillisOfMostRecentStatusChange AS INT64))) AS most_recent_status_changed_at,
            SAFE_CAST(timestampMillisOfNmrDueToMinStableCrhTime AS INT64)      AS timestamp_millis_of_nmr_due_to_min_stable_crh_time,
            currentMultiGroupStatus                                             AS current_multi_group_status,
            SAFE_CAST(currentModelingMultiGroup AS INT64)                      AS current_modeling_multi_group,
            SAFE_CAST(timestampMinuteOfFinalScoringOutput AS INT64)            AS timestamp_minute_of_final_scoring_output,
            SAFE_CAST(timestampMillisOfFirstNmrDueToMinStableCrhTime AS INT64) AS timestamp_millis_of_first_nmr_due_to_min_stable_crh_time,
            _data_date,
            _gcs_prefix,
            ROW_NUMBER() OVER (
                PARTITION BY noteId
                ORDER BY SAFE_CAST(timestampMinuteOfFinalScoringOutput AS INT64) DESC,
                         _source_filename DESC
            ) AS rn
        FROM `birdwatch2025.bronze.note_status_history`
        WHERE _data_date = snapshot_date
          AND noteId IS NOT NULL AND noteId != ''
    )
    SELECT * EXCEPT (rn)
    FROM deduped
    WHERE rn = 1
);

CREATE OR REPLACE VIEW `birdwatch2025.silver.note_status_history` AS
SELECT * FROM `birdwatch2025.silver.note_status_history_at`(
    (SELECT MAX(_data_date) FROM `birdwatch2025.bronze.note_status_history`)
);

-- ---------------------------------------------------------------------------
-- note_requests
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TABLE FUNCTION `birdwatch2025.silver.note_requests_at`(snapshot_date DATE) AS (
    SELECT
        CAST(tweetId AS INT64)                                                  AS tweet_id,
        SAFE_CAST(noteRequestFeedEligibleAtMillis AS INT64)                    AS note_request_feed_eligible_at_millis,
        IF(noteRequestFeedEligibleAtMillis IS NULL OR noteRequestFeedEligibleAtMillis IN ('-1', ''), NULL,
            TIMESTAMP_MILLIS(SAFE_CAST(noteRequestFeedEligibleAtMillis AS INT64))) AS note_request_feed_eligible_at,
        SAFE_CAST(apiSmallFeedEligibleAtMillis AS INT64)                       AS api_small_feed_eligible_at_millis,
        IF(apiSmallFeedEligibleAtMillis IS NULL OR apiSmallFeedEligibleAtMillis IN ('-1', ''), NULL,
            TIMESTAMP_MILLIS(SAFE_CAST(apiSmallFeedEligibleAtMillis AS INT64)))    AS api_small_feed_eligible_at,
        SAFE_CAST(apiLargeFeedEligibleAtMillis AS INT64)                       AS api_large_feed_eligible_at_millis,
        IF(apiLargeFeedEligibleAtMillis IS NULL OR apiLargeFeedEligibleAtMillis IN ('-1', ''), NULL,
            TIMESTAMP_MILLIS(SAFE_CAST(apiLargeFeedEligibleAtMillis AS INT64)))    AS api_large_feed_eligible_at,
        SAFE_CAST(apiXlFeedEligibleAtMillis AS INT64)                          AS api_xl_feed_eligible_at_millis,
        IF(apiXlFeedEligibleAtMillis IS NULL OR apiXlFeedEligibleAtMillis IN ('-1', ''), NULL,
            TIMESTAMP_MILLIS(SAFE_CAST(apiXlFeedEligibleAtMillis AS INT64)))       AS api_xl_feed_eligible_at,
        sourceLinks                                                             AS source_links,
        suggestions,
        _data_date,
        _gcs_prefix
    FROM `birdwatch2025.bronze.note_requests`
    WHERE _data_date = snapshot_date
      AND tweetId IS NOT NULL AND tweetId != ''
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY tweetId
        ORDER BY SAFE_CAST(noteRequestFeedEligibleAtMillis AS INT64) DESC,
                 _source_filename DESC
    ) = 1
);

CREATE OR REPLACE VIEW `birdwatch2025.silver.note_requests` AS
SELECT * FROM `birdwatch2025.silver.note_requests_at`(
    (SELECT MAX(_data_date) FROM `birdwatch2025.bronze.note_requests`)
);
