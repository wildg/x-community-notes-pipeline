-- Gold layer: BI-ready views for Looker Studio
-- Run after 03_gold_dimensions.sql and 04_gold_facts.sql

-- Current scoring status per note (latest snapshot per note_id)
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_current_note_status` AS
SELECT s.*
FROM `birdwatch2025.gold.fact_note_status_snapshots` s
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY s.note_id
    ORDER BY s.timestamp_minute_of_final_scoring_output DESC
) = 1;

-- Weekly note creation counts by creator_type (AI vs Human)
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_weekly_note_counts` AS
SELECT
    EXTRACT(YEAR FROM created_at)   AS yr,
    EXTRACT(WEEK FROM created_at)   AS wk,
    DATE_TRUNC(DATE(created_at), WEEK(MONDAY)) AS week_start,
    creator_type,
    COUNT(*)                        AS note_count
FROM `birdwatch2025.gold.dim_notes`
WHERE is_current = TRUE
GROUP BY yr, wk, week_start, creator_type
ORDER BY week_start, creator_type;

-- Publication funnel: notes written → rated → currently rated helpful
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_publication_funnel` AS
SELECT
    COUNT(DISTINCT n.note_id)                                                               AS total_notes_written,
    COUNT(DISTINCT r.note_id)                                                               AS total_notes_rated,
    COUNT(DISTINCT IF(s.current_status = 'CURRENTLY_RATED_HELPFUL', s.note_id, NULL))      AS total_notes_crh,
    COUNT(DISTINCT IF(s.current_status = 'CURRENTLY_RATED_NOT_HELPFUL', s.note_id, NULL))  AS total_notes_crnh,
    COUNT(DISTINCT IF(s.current_status = 'NEEDS_MORE_RATINGS', s.note_id, NULL))           AS total_notes_nmr
FROM `birdwatch2025.gold.dim_notes` n
LEFT JOIN `birdwatch2025.gold.fact_ratings` r
    ON n.note_id = r.note_id
LEFT JOIN `birdwatch2025.gold.v_current_note_status` s
    ON n.note_id = s.note_id
WHERE n.is_current = TRUE;

-- Rater lifecycle: full SCD2 enrollment history per user
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_rater_lifecycle` AS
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
FROM `birdwatch2025.gold.dim_users`
ORDER BY participant_id, valid_from;

-- Top tweets by note volume (current notes only)
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_top_tweets_by_notes` AS
SELECT
    tweet_id,
    COUNT(*) AS note_count,
    COUNTIF(creator_type = 'AI')    AS ai_note_count,
    COUNTIF(creator_type = 'Human') AS human_note_count
FROM `birdwatch2025.gold.dim_notes`
WHERE is_current = TRUE
GROUP BY tweet_id
ORDER BY note_count DESC;

-- Contributor score panel: helpful ratings received per note author per day
CREATE OR REPLACE VIEW `birdwatch2025.gold.v_contributor_score_panel` AS
SELECT
    n.author_participant_id,
    u.enrollment_state,
    DATE(r.created_at)                          AS rating_date,
    COUNT(*)                                    AS ratings_received,
    COUNTIF(r.helpfulness_level = 'HELPFUL')    AS helpful_count,
    COUNTIF(r.helpfulness_level = 'NOT_HELPFUL') AS not_helpful_count
FROM `birdwatch2025.gold.fact_ratings` r
JOIN `birdwatch2025.gold.dim_notes` n
    ON r.note_id = n.note_id AND n.is_current = TRUE
LEFT JOIN `birdwatch2025.gold.dim_users` u
    ON n.author_participant_id = u.participant_id AND u.is_current = TRUE
GROUP BY n.author_participant_id, u.enrollment_state, rating_date
ORDER BY n.author_participant_id, rating_date;
