-- ============================================================================
-- X Community Notes — Ad Hoc Analysis Queries
-- Dataset: birdwatch2025.gold  (BigQuery console: console.cloud.google.com)
--
-- All queries run against the Gold layer (star schema).
-- Partition tip: adding WHERE clauses on partition keys restricts scan size:
--   dim_notes / dim_users  → valid_from DATE
--   fact_ratings           → rating_date_id DATE
--   fact_note_status_snapshots → snapshot_date_id DATE
-- ============================================================================


-- ============================================================================
-- SECTION 1: USER ENROLLMENT FLOW
-- How contributors progress through enrollment states (newUser → earnedIn)
-- creator_type is derived from enrollmentState — see SECTION 2 for AI proxy
-- ============================================================================

-- 1a. Current enrollment state distribution across all contributors
SELECT
    enrollment_state,
    COUNT(*)                                                    AS user_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)         AS pct_of_total
FROM `birdwatch2025.gold.dim_users`
WHERE is_current = TRUE
GROUP BY enrollment_state
ORDER BY user_count DESC;


-- 1b. Full enrollment history for one user — shows every state change the pipeline observed
-- Replace the participant_id value with the hashed ID you want to inspect.
-- valid_to IS NULL = the user is currently in that state.
SELECT
    participant_id,
    enrollment_state,
    valid_from                                                  AS state_started,
    valid_to                                                    AS state_ended,
    COALESCE(
        DATE_DIFF(valid_to, valid_from, DAY),
        DATE_DIFF(CURRENT_DATE(), valid_from, DAY)
    )                                                           AS days_in_state,
    is_current,
    is_deleted
FROM `birdwatch2025.gold.dim_users`
WHERE participant_id = 'REPLACE_WITH_PARTICIPANT_ID'
ORDER BY valid_from;


-- 1c. How long do users stay as 'newUser' before transitioning to earnedIn / apiEarnedIn?
-- Only counts users who have already left newUser (valid_to IS NOT NULL).
WITH new_user_spans AS (
    SELECT
        participant_id,
        DATE_DIFF(valid_to, valid_from, DAY) AS days_as_new_user
    FROM `birdwatch2025.gold.dim_users`
    WHERE enrollment_state = 'newUser'
      AND valid_to IS NOT NULL
)
SELECT
    COUNT(*)                                                    AS users_who_progressed,
    ROUND(AVG(days_as_new_user), 1)                             AS avg_days,
    APPROX_QUANTILES(days_as_new_user, 100)[OFFSET(25)]        AS p25_days,
    APPROX_QUANTILES(days_as_new_user, 100)[OFFSET(50)]        AS median_days,
    APPROX_QUANTILES(days_as_new_user, 100)[OFFSET(75)]        AS p75_days,
    APPROX_QUANTILES(days_as_new_user, 100)[OFFSET(90)]        AS p90_days,
    MAX(days_as_new_user)                                       AS max_days
FROM new_user_spans;


-- 1d. Monthly count of users entering each enrollment state
-- Tracks the size of the new-user pipeline and earned-in cohorts over time.
SELECT
    DATE_TRUNC(DATE(last_state_changed_at), MONTH)             AS month,
    enrollment_state,
    COUNT(DISTINCT participant_id)                              AS users
FROM `birdwatch2025.gold.dim_users`
WHERE is_current = TRUE
  AND last_state_changed_at IS NOT NULL
GROUP BY month, enrollment_state
ORDER BY month, enrollment_state;


-- ============================================================================
-- SECTION 2: AI VS HUMAN NOTES
-- creator_type = 'AI'     → author had enrollmentState = 'apiEarnedIn' (API-written)
-- creator_type = 'Human'  → all other active contributors
-- creator_type = 'Unknown'→ author not found in the enrollment snapshot at load time
-- ============================================================================

-- 2a. Current note count by creator_type
SELECT
    creator_type,
    COUNT(*)                                                    AS note_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)         AS pct_of_total
FROM `birdwatch2025.gold.dim_notes`
WHERE is_current = TRUE
GROUP BY creator_type
ORDER BY note_count DESC;


-- 2b. Current scoring status breakdown by creator_type
-- Compares how often AI vs Human notes reach CURRENTLY_RATED_HELPFUL (CRH)
SELECT
    n.creator_type,
    s.current_status,
    COUNT(*)                                                    AS note_count,
    ROUND(
        COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (PARTITION BY n.creator_type),
        2
    )                                                           AS pct_within_creator_type
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
GROUP BY n.creator_type, s.current_status
ORDER BY n.creator_type, note_count DESC;


-- 2c. Helpfulness ratings received per note, broken down by creator_type
-- A proxy for community engagement and impact
SELECT
    n.creator_type,
    COUNT(DISTINCT n.note_id)                                   AS notes_with_ratings,
    COUNT(r.rating_sk)                                          AS total_ratings,
    ROUND(COUNT(r.rating_sk) / COUNT(DISTINCT n.note_id), 1)   AS avg_ratings_per_note,
    COUNTIF(r.helpfulness_level = 'HELPFUL')                    AS helpful_votes,
    COUNTIF(r.helpfulness_level = 'NOT_HELPFUL')                AS not_helpful_votes,
    ROUND(
        SAFE_DIVIDE(
            COUNTIF(r.helpfulness_level = 'HELPFUL'),
            COUNTIF(r.helpfulness_level IN ('HELPFUL', 'NOT_HELPFUL'))
        ) * 100,
        1
    )                                                           AS pct_helpful
FROM `birdwatch2025.gold.dim_notes` n
JOIN `birdwatch2025.gold.fact_ratings` r ON n.note_id = r.note_id
WHERE n.is_current = TRUE
GROUP BY n.creator_type
ORDER BY n.creator_type;


-- 2d. Monthly AI vs Human note creation trend
-- Use this to see if AI authorship is growing, shrinking, or stable over time.
SELECT
    DATE_TRUNC(DATE(created_at), MONTH)                        AS month,
    creator_type,
    COUNT(*)                                                    AS notes_created
FROM `birdwatch2025.gold.dim_notes`
WHERE is_current = TRUE
GROUP BY month, creator_type
ORDER BY month, creator_type;


-- ============================================================================
-- SECTION 3: NOTE LIFECYCLE — HOW A NOTE CHANGES STATUS OVER TIME
-- ============================================================================

-- 3a. Full scoring history for one note — shows how current_status changed across
-- X's daily algorithm runs. Replace REPLACE_WITH_NOTE_ID with an INT64 note ID.
SELECT
    note_id,
    snapshot_date_id                                            AS observed_on,
    current_status,
    current_status_changed_at,
    first_non_nmr_status,
    first_non_nmr_status_at,
    most_recent_non_nmr_status,
    current_decided_by,
    current_core_status,
    current_expansion_status
FROM `birdwatch2025.gold.fact_note_status_snapshots`
WHERE note_id = REPLACE_WITH_NOTE_ID
ORDER BY timestamp_minute_of_final_scoring_output;


-- 3b. Attribute change history for one note (SCD2 versions in dim_notes)
-- Shows if the note's text, classification, or creator_type ever changed.
-- Replace REPLACE_WITH_NOTE_ID with an INT64 note ID.
SELECT
    note_id,
    valid_from,
    valid_to,
    classification,
    creator_type,
    summary,
    trustworthy_sources,
    is_collaborative_note,
    is_current,
    is_deleted
FROM `birdwatch2025.gold.dim_notes`
WHERE note_id = REPLACE_WITH_NOTE_ID
ORDER BY valid_from;


-- 3c. Notes that have ever left "Needs More Ratings" — counts and avg time to first outcome
-- first_non_nmr_status = the first definitive verdict a note received
SELECT
    n.creator_type,
    s.first_non_nmr_status                                      AS first_outcome,
    COUNT(*)                                                     AS note_count,
    ROUND(
        AVG(TIMESTAMP_DIFF(s.first_non_nmr_status_at, s.note_created_at, HOUR)) / 24.0,
        1
    )                                                            AS avg_days_to_first_outcome
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
WHERE s.first_non_nmr_status_at IS NOT NULL
GROUP BY n.creator_type, first_outcome
ORDER BY n.creator_type, note_count DESC;


-- 3d. Notes that were once CRH but have since changed status (status reversals)
SELECT
    s.note_id,
    n.creator_type,
    s.first_non_nmr_status,
    s.first_non_nmr_status_at,
    s.current_status,
    s.current_status_changed_at,
    TIMESTAMP_DIFF(s.current_status_changed_at, s.first_non_nmr_status_at, DAY) AS days_between_statuses
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
WHERE s.first_non_nmr_status = 'CURRENTLY_RATED_HELPFUL'
  AND s.current_status != 'CURRENTLY_RATED_HELPFUL'
ORDER BY days_between_statuses;


-- ============================================================================
-- SECTION 4: MONTHLY STATISTICS
-- ============================================================================

-- 4a. Notes created each month with current status breakdown
-- Combines note creation date with the outcome each note has reached so far
SELECT
    DATE_TRUNC(DATE(n.created_at), MONTH)                      AS creation_month,
    s.current_status,
    COUNT(*)                                                    AS note_count
FROM `birdwatch2025.gold.dim_notes` n
JOIN `birdwatch2025.gold.v_current_note_status` s
    ON n.note_id = s.note_id
WHERE n.is_current = TRUE
GROUP BY creation_month, s.current_status
ORDER BY creation_month, s.current_status;


-- 4b. Monthly note counts: AI vs Human vs Unknown, with CRH rate per creator type
SELECT
    DATE_TRUNC(DATE(n.created_at), MONTH)                      AS creation_month,
    n.creator_type,
    COUNT(*)                                                    AS notes_written,
    COUNTIF(s.current_status = 'CURRENTLY_RATED_HELPFUL')      AS crh_notes,
    COUNTIF(s.current_status = 'CURRENTLY_RATED_NOT_HELPFUL')  AS crnh_notes,
    COUNTIF(s.current_status = 'NEEDS_MORE_RATINGS')           AS nmr_notes,
    ROUND(
        SAFE_DIVIDE(
            COUNTIF(s.current_status = 'CURRENTLY_RATED_HELPFUL'),
            COUNT(*)
        ) * 100,
        1
    )                                                           AS crh_rate_pct
FROM `birdwatch2025.gold.dim_notes` n
LEFT JOIN `birdwatch2025.gold.v_current_note_status` s
    ON n.note_id = s.note_id
WHERE n.is_current = TRUE
GROUP BY creation_month, n.creator_type
ORDER BY creation_month, n.creator_type;


-- 4c. Monthly rating volume — how much community rating activity happened each month
SELECT
    DATE_TRUNC(rating_date_id, MONTH)                          AS month,
    COUNT(*)                                                    AS total_ratings,
    COUNTIF(helpfulness_level = 'HELPFUL')                     AS helpful_votes,
    COUNTIF(helpfulness_level = 'SOMEWHAT_HELPFUL')            AS somewhat_helpful_votes,
    COUNTIF(helpfulness_level = 'NOT_HELPFUL')                 AS not_helpful_votes,
    COUNT(DISTINCT rater_participant_id)                        AS unique_raters,
    COUNT(DISTINCT note_id)                                     AS notes_rated
FROM `birdwatch2025.gold.fact_ratings`
GROUP BY month
ORDER BY month;


-- 4d. Pipeline health check — runs per month and success rate
-- Verify continuous daily coverage for the date range you care about.
SELECT
    DATE_TRUNC(data_date, MONTH)                               AS month,
    COUNTIF(status = 'SUCCESS')                                 AS full_pipeline_runs,
    COUNTIF(status = 'SUCCESS_BRONZE')                          AS bronze_only_runs,
    COUNTIF(status = 'FAILED')                                  AS failed_runs,
    MIN(data_date)                                              AS earliest_data_date,
    MAX(data_date)                                              AS latest_data_date
FROM `birdwatch2025.gold.pipeline_log`
GROUP BY month
ORDER BY month;


-- ============================================================================
-- SECTION 5: TIME TO HELPFUL — HOW LONG DOES IT TAKE A NOTE TO BECOME CRH?
-- CRH = CURRENTLY_RATED_HELPFUL, the gold-standard "useful note" outcome
-- ============================================================================

-- 5a. Average and median time from note creation to first non-NMR outcome, by creator_type
-- Use this to compare whether AI or Human notes get reviewed faster
SELECT
    n.creator_type,
    s.first_non_nmr_status                                      AS outcome,
    COUNT(*)                                                    AS note_count,
    ROUND(
        AVG(TIMESTAMP_DIFF(s.first_non_nmr_status_at, s.note_created_at, HOUR)) / 24.0,
        1
    )                                                           AS avg_days_to_outcome,
    ROUND(
        APPROX_QUANTILES(
            TIMESTAMP_DIFF(s.first_non_nmr_status_at, s.note_created_at, HOUR), 100
        )[OFFSET(50)] / 24.0,
        1
    )                                                           AS median_days_to_outcome
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
WHERE s.first_non_nmr_status_at IS NOT NULL
  AND s.note_created_at IS NOT NULL
GROUP BY n.creator_type, outcome
ORDER BY n.creator_type, note_count DESC;


-- 5b. Full time-to-CRH distribution (percentiles), AI vs Human
-- Focuses only on notes that are currently CURRENTLY_RATED_HELPFUL
SELECT
    n.creator_type,
    COUNT(*)                                                     AS crh_notes,
    ROUND(
        APPROX_QUANTILES(
            TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR), 100
        )[OFFSET(25)] / 24.0, 1
    )                                                            AS p25_days,
    ROUND(
        APPROX_QUANTILES(
            TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR), 100
        )[OFFSET(50)] / 24.0, 1
    )                                                            AS median_days,
    ROUND(
        AVG(TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR)) / 24.0,
        1
    )                                                            AS avg_days,
    ROUND(
        APPROX_QUANTILES(
            TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR), 100
        )[OFFSET(75)] / 24.0, 1
    )                                                            AS p75_days,
    ROUND(
        APPROX_QUANTILES(
            TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR), 100
        )[OFFSET(90)] / 24.0, 1
    )                                                            AS p90_days
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
WHERE s.current_status = 'CURRENTLY_RATED_HELPFUL'
  AND s.current_status_changed_at IS NOT NULL
  AND s.note_created_at IS NOT NULL
GROUP BY n.creator_type
ORDER BY n.creator_type;


-- 5c. Monthly cohort: average days to CRH for notes created that month
-- Tracks whether the time-to-helpful is getting faster or slower over the dataset window
SELECT
    DATE_TRUNC(DATE(s.note_created_at), MONTH)                  AS creation_month,
    n.creator_type,
    COUNT(*)                                                     AS crh_note_count,
    ROUND(
        AVG(TIMESTAMP_DIFF(s.current_status_changed_at, s.note_created_at, HOUR)) / 24.0,
        1
    )                                                            AS avg_days_to_crh
FROM `birdwatch2025.gold.v_current_note_status` s
JOIN `birdwatch2025.gold.dim_notes` n
    ON s.note_id = n.note_id AND n.is_current = TRUE
WHERE s.current_status = 'CURRENTLY_RATED_HELPFUL'
  AND s.current_status_changed_at IS NOT NULL
  AND s.note_created_at IS NOT NULL
GROUP BY creation_month, n.creator_type
ORDER BY creation_month, n.creator_type;
