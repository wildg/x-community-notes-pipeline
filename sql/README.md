# SQL — Schema Reference

This folder contains all BigQuery DDL and view definitions for the pipeline, organized by medallion layer. Run the files in order (01 → 05) when setting up a fresh environment.

```
01_bronze.sql          Raw ingestion tables
02_silver.sql          Cleaned views over Bronze
03_gold_dimensions.sql SCD2 dimension tables + pipeline log
04_gold_facts.sql      Fact tables
05_gold_views.sql      BI-ready views for Power BI / Looker Studio
```

---

## 01_bronze.sql — Raw Ingestion Layer (`birdwatch2025.bronze`)

Bronze is the landing zone. The ETL appends data here daily and never truncates it — every historical run is preserved as a separate `_data_date` partition. All source columns are stored as `STRING` exactly as they come off the TSV, avoiding any type errors at ingest time.

Every Bronze table shares the same four ETL metadata columns:

| Column | Type | Description |
|---|---|---|
| `_gcs_prefix` | STRING | GCS path prefix the file was downloaded from, e.g. `0625-0622-` |
| `_data_date` | DATE | The date the data represents (download date − 3 days). Used as the partition key. |
| `_load_timestamp` | TIMESTAMP | When the ETL appended this batch |
| `_source_filename` | STRING | The specific GCS blob name, e.g. `0625-0622-ratings-00003.zip` |

### `bronze.notes`

One row per community note. Source: `notes-*.zip` (~3 shards/day). Clustered by `noteId`.

| Column | Source field | Description |
|---|---|---|
| `noteId` | `noteId` | Unique note identifier |
| `noteAuthorParticipantId` | `noteAuthorParticipantId` | Hashed contributor ID of the note author |
| `createdAtMillis` | `createdAtMillis` | Note creation time as Unix milliseconds |
| `tweetId` | `tweetId` | The tweet the note was written about |
| `classification` | `classification` | Top-level classification: `MISINFORMED_OR_POTENTIALLY_MISLEADING` or `NOT_MISLEADING` |
| `believable` | `believable` | Legacy field: how believable the misleading content is |
| `harmful` | `harmful` | Legacy field: potential for harm |
| `validationDifficulty` | `validationDifficulty` | Legacy field: how hard it is to validate the claim |
| `misleadingOther` … `misleadingSatire` | 7 fields | Binary flags (0/1) for specific misleading sub-categories |
| `notMisleadingOther` … `notMisleadingPersonalOpinion` | 5 fields | Binary flags for reasons the content is not misleading |
| `trustworthySources` | `trustworthySources` | 1 if the note cites trustworthy sources |
| `summary` | `summary` | Free-text note content written by the contributor |
| `isMediaNote` | `isMediaNote` | 1 if the note is attached to media (image/video) |
| `isCollaborativeNote` | `isCollaborativeNote` | 1 if the note was written collaboratively |

### `bronze.ratings`

One row per rating submitted on a note. Source: `ratings-*.zip` (~7 shards/day). Clustered by `(noteId, raterParticipantId)`.

| Column | Description |
|---|---|
| `noteId` | The note being rated |
| `raterParticipantId` | Hashed contributor ID of the rater |
| `createdAtMillis` | Rating submission time as Unix milliseconds |
| `version` | Rating schema version |
| `agree` / `disagree` | Whether the rater agreed or disagreed with the note's claim |
| `helpful` / `notHelpful` | Top-level helpfulness vote |
| `helpfulnessLevel` | Enum: `HELPFUL`, `SOMEWHAT_HELPFUL`, `NOT_HELPFUL` |
| `helpfulOther` … `helpfulUnbiasedLanguage` | 9 binary flags for reasons the note is helpful |
| `notHelpfulOther` … `notHelpfulNoteNotNeeded` | 11 binary flags for reasons the note is not helpful |
| `ratedOnTweetId` | Tweet the rater saw when submitting the rating (may differ from `noteId`'s tweet) |
| `ratingSourceBucketed` | Bucketed source of how the rater encountered the note |
| `suggestion` / `suggestionId` | Alternative note text suggested by the rater, if any |

### `bronze.note_status_history`

One row per scoring output snapshot for each note. Source: `noteStatusHistory-*.zip` (1 shard/day). Clustered by `noteId`.

Each daily file reflects the latest scoring algorithm output — it is not cumulative. The ETL appends each day's snapshot as a new partition, enabling longitudinal status analysis.

| Column | Description |
|---|---|
| `noteId` | The note being scored |
| `noteAuthorParticipantId` | Note author's hashed ID |
| `createdAtMillis` | Note creation time |
| `timestampMillisOfFirstNonNMRStatus` | When the note first left "Needs More Ratings" |
| `firstNonNMRStatus` | The first status after leaving NMR |
| `timestampMillisOfCurrentStatus` | When the current status was assigned |
| `currentStatus` | Current status: `CURRENTLY_RATED_HELPFUL`, `CURRENTLY_RATED_NOT_HELPFUL`, `NEEDS_MORE_RATINGS` |
| `timestampMillisOfLatestNonNMRStatus` | Most recent time the note had a non-NMR status |
| `mostRecentNonNMRStatus` | Most recent non-NMR status value |
| `timestampMillisOfStatusLock` / `lockedStatus` | If the status is locked, when and to what |
| `timestampMillisOfRetroLock` | Retroactive lock timestamp |
| `currentCoreStatus` | Core model status |
| `currentExpansionStatus` | Expansion model status |
| `currentGroupStatus` | Group model status |
| `currentDecidedBy` | Which model/group decided the current status |
| `currentModelingGroup` | Numeric modeling group |
| `timestampMillisOfMostRecentStatusChange` | Most recent status change (any type) |
| `timestampMillisOfNmrDueToMinStableCrhTime` | When NMR was assigned due to minimum stable CRH time |
| `currentMultiGroupStatus` / `currentModelingMultiGroup` | Multi-group model status and group |
| `timestampMinuteOfFinalScoringOutput` | Minute-resolution scoring run timestamp — used as the natural dedup key with `noteId` in Gold |
| `timestampMillisOfFirstNmrDueToMinStableCrhTime` | First NMR due to minimum stable CRH time |

### `bronze.user_enrollment`

One row per contributor. Source: `userEnrollment-*.zip` (1 shard/day). Clustered by `participantId`.

| Column | Description |
|---|---|
| `participantId` | Hashed contributor ID (natural key) |
| `enrollmentState` | Current enrollment state — see note on `creator_type` below |
| `successfulRatingNeededToEarnIn` | Number of successful ratings needed to achieve "Earned In" status |
| `timestampOfLastStateChange` | Unix milliseconds of the most recent enrollment state change |
| `timestampOfLastEarnOut` | Unix milliseconds of last "earn out" event. The sentinel value `'1'` means the contributor has never earned out — treated as NULL in Silver. |
| `modelingPopulation` | Broad population grouping used by the scoring algorithm |
| `modelingGroup` | Numeric scoring group within the population |
| `numberOfTimesEarnedOut` | How many times the contributor has lost "Earned In" status |

**`enrollmentState` values and `creator_type`:**

`enrollmentState` drives the `creator_type` field derived in Silver and propagated to `dim_notes`:

| `enrollmentState` | `creator_type` |
|---|---|
| `apiEarnedIn` | `AI` — note was created via the API by an automated system |
| Any other value | `Human` — note was created by a human contributor |
| NULL or empty | `Unknown` |

### `bronze.note_requests`

One row per tweet flagged for note creation. Source: `batSignals-*.zip` (1 shard/day). Clustered by `tweetId`. Note: unlike the other datasets, this table does **not** include a contributor ID — we don't know who flagged the tweet.

| Column | Description |
|---|---|
| `tweetId` | The tweet being flagged for a community note |
| `noteRequestFeedEligibleAtMillis` | When this tweet became eligible to show note requests in the main feed |
| `apiSmallFeedEligibleAtMillis` | Eligibility time for the small API feed tier |
| `apiLargeFeedEligibleAtMillis` | Eligibility time for the large API feed tier |
| `apiXlFeedEligibleAtMillis` | Eligibility time for the XL API feed tier |
| `sourceLinks` | JSON array of URLs associated with the tweet |
| `suggestions` | JSON array of note text suggestions from contributors |

---

## 02_silver.sql — Cleaning Layer (`birdwatch2025.silver`)

Silver tables are **BigQuery views**, not physical tables. They run on demand against the latest Bronze partition and apply three transformations:

1. **Type casting** — all STRING columns from Bronze are cast to their real types (`INT64`, `TIMESTAMP`, etc.) using `SAFE_CAST()` to avoid failures on malformed rows
2. **Column renaming** — `camelCase` source names become `snake_case`
3. **Deduplication** — each view uses `ROW_NUMBER() OVER (PARTITION BY <natural_key> ORDER BY ...)` to keep only the most recent row per entity

Because Silver is a view, it automatically reflects the most recent `_data_date` partition in Bronze without any ETL action. To query historical data, query Bronze directly with a `WHERE _data_date = '...'` filter.

### `silver.notes`

Cleaned version of `bronze.notes`. Dedup key: `noteId` (latest `createdAtMillis` wins).

All `misleading*`, `notMisleading*`, `trustworthySources`, `isMediaNote`, and `isCollaborativeNote` flags are cast from STRING to `INT64` using `SAFE_CAST` (returns NULL on unexpected values rather than failing).

### `silver.user_enrollment`

Cleaned version of `bronze.user_enrollment`. Dedup key: `participantId` (latest `timestampOfLastStateChange` wins).

Two important transformations happen here:

- **`last_earn_out_at`**: `timestampOfLastEarnOut = '1'` is a sentinel for "never earned out" in the source data. Silver converts this to NULL rather than trying to parse it as a timestamp.
- **`creator_type`**: Derived here and passed through to `dim_notes` at load time:
  - `enrollmentState = 'apiEarnedIn'` → `'AI'`
  - NULL or empty → `'Unknown'`
  - Any other value → `'Human'`

### `silver.ratings`

Cleaned version of `bronze.ratings`. Dedup key: `(noteId, raterParticipantId)` (latest `createdAtMillis` wins). All binary flag columns cast to `INT64`.

### `silver.note_status_history`

Cleaned version of `bronze.note_status_history`. Dedup key: `noteId` (latest `timestampMinuteOfFinalScoringOutput` wins — this keeps the most recent scoring run per note).

Every timestamp column gets two representations: the raw millisecond integer (e.g. `timestamp_millis_of_current_status`) and a human-readable `TIMESTAMP` conversion (e.g. `current_status_changed_at`). NULL/empty and sentinel values (`-1`) are converted to NULL.

### `silver.note_requests`

Cleaned version of `bronze.note_requests`. Dedup key: `tweetId` (latest `noteRequestFeedEligibleAtMillis` wins). The sentinel value `-1` is treated as NULL across all feed eligibility timestamp columns.

---

## 03_gold_dimensions.sql — Dimension Tables (`birdwatch2025.gold`)

Gold dimension tables are physical tables that the ETL loads daily via BigQuery `MERGE` statements. They support **SCD Type 2** — when a tracked attribute changes, the old row is closed (its `valid_to` is set to yesterday) and a new row is inserted with `valid_from = today`. Logical deletions are also tracked: if a row is present in Gold but missing from Silver, it is marked `is_deleted = TRUE` without being removed.

**SCD2 tracking columns common to both dimension tables:**

| Column | Description |
|---|---|
| `row_hash` | MD5 hash of all tracked attribute columns. Change detection compares hashes rather than column-by-column. |
| `valid_from` | The date this version of the record became active |
| `valid_to` | The date this version was superseded (NULL if currently active) |
| `is_current` | TRUE for the active version of the record |
| `is_deleted` | TRUE if the record was present in Gold but absent from the next Silver snapshot |
| `deleted_detected_at` | The `_data_date` when the deletion was first noticed |
| `dw_created_at` | When this row was first inserted into Gold |
| `dw_updated_at` | When this row was last updated (i.e., when `valid_to` or `is_deleted` was set) |

### `gold.dim_notes`

One row per version of each community note. Natural key: `note_id`. Surrogate key: `note_sk` (ETL-managed `INT64`).

Partitioned by `valid_from`, clustered by `(note_id, is_current)`.

**SCD2 change triggers** (a change in any of these columns creates a new version row):
`classification`, `summary`, `believable`, `harmful`, `validation_difficulty`, all `misleading_*` and `not_misleading_*` flags, `trustworthy_sources`, `is_media_note`, `is_collaborative_note`, `creator_type`

| Column | Source | Description |
|---|---|---|
| `note_sk` | ETL | Surrogate key |
| `note_id` | `silver.notes.note_id` | Natural key |
| `author_participant_id` | `silver.notes` | Note author's hashed ID → joins to `dim_users.participant_id` |
| `tweet_id` | `silver.notes` | Tweet this note was written about → joins to `fact_note_requests.tweet_id` |
| `created_at` / `created_at_millis` | `silver.notes` | Note creation time |
| `classification` | `silver.notes` | Top-level classification |
| `believable`, `harmful`, `validation_difficulty` | `silver.notes` | Legacy categorical fields |
| `misleading_*` (7 columns) | `silver.notes` | Specific misleading sub-category flags |
| `not_misleading_*` (5 columns) | `silver.notes` | Specific not-misleading reason flags |
| `trustworthy_sources` | `silver.notes` | Cites trustworthy sources flag |
| `summary` | `silver.notes` | Free-text note body |
| `is_media_note` / `is_collaborative_note` | `silver.notes` | Note type flags |
| `creator_type` | `silver.user_enrollment` (via join on `author_participant_id`) | `'AI'`, `'Human'`, or `'Unknown'` — derived at load time, not from the notes file itself |

### `gold.dim_users`

One row per version of each contributor's enrollment record. Natural key: `participant_id`. Surrogate key: `user_sk`.

Partitioned by `valid_from`, clustered by `(participant_id, is_current)`.

**SCD2 change triggers:** `enrollment_state`, `modeling_population`, `modeling_group`, `number_of_times_earned_out`, `successful_rating_needed_to_earn_in`

| Column | Source | Description |
|---|---|---|
| `user_sk` | ETL | Surrogate key |
| `participant_id` | `silver.user_enrollment` | Hashed contributor ID (natural key) |
| `enrollment_state` | `silver.user_enrollment` | Current state, e.g. `EARNED_IN`, `EARNED_OUT_1`, `apiEarnedIn` |
| `successful_rating_needed_to_earn_in` | `silver.user_enrollment` | Ratings threshold to earn in |
| `timestamp_of_last_state_change` / `last_state_changed_at` | `silver.user_enrollment` | Most recent state transition (raw millis + parsed timestamp) |
| `timestamp_of_last_earn_out` / `last_earn_out_at` | `silver.user_enrollment` | Last earn-out event. NULL if never earned out (source sentinel `'1'` is handled in Silver). |
| `modeling_population` | `silver.user_enrollment` | Broad scoring population group |
| `modeling_group` | `silver.user_enrollment` | Numeric scoring subgroup |
| `number_of_times_earned_out` | `silver.user_enrollment` | Total earn-out count |

### `gold.pipeline_log`

Operational log written by the load Cloud Function at the end of every pipeline run. Partitioned by `run_date`.

| Column | Description |
|---|---|
| `run_date` | Calendar date the pipeline ran |
| `gcs_prefix` | The `MMDD-MMDD-` prefix processed (e.g. `0625-0622-`) |
| `data_date` | The data date represented by that prefix |
| `status` | `SUCCESS`, `FAILED`, or `PARTIAL` |
| `notes_rows` … `requests_rows` | Bronze row counts appended for each category in this run |
| `error_message` | Exception message if `status = FAILED` |
| `started_at` / `completed_at` | Pipeline wall-clock time |

---

## 04_gold_facts.sql — Fact Tables (`birdwatch2025.gold`)

Fact tables are append-only (except `fact_note_requests`, which is upserted). The ETL inserts only rows that don't already exist, using the natural composite key as the dedup guard.

### `gold.fact_ratings`

One row per unique rating. Grain: `(note_id, rater_participant_id)`. Partitioned by `rating_date_id`, clustered by `(note_id, rater_participant_id)`.

Ratings are immutable once submitted — the ETL uses `INSERT WHERE NOT EXISTS` on `(note_id, rater_participant_id)`.

| Column | Description |
|---|---|
| `rating_sk` | ETL surrogate key |
| `note_id` | Rated note's natural key |
| `note_sk` | FK → `dim_notes.note_sk` (current version at load time) |
| `rater_participant_id` | Rater's natural key |
| `rater_user_sk` | FK → `dim_users.user_sk` (current version at load time) |
| `rating_date_id` | DATE of the rating — use for filtering in Power BI |
| `agree` / `disagree` | Whether the rater agreed with the note's claim |
| `helpful` / `not_helpful` | Top-level helpfulness vote |
| `helpfulness_level` | `HELPFUL`, `SOMEWHAT_HELPFUL`, or `NOT_HELPFUL` |
| `helpful_*` (9 columns) | Specific reasons the note was rated helpful |
| `not_helpful_*` (11 columns) | Specific reasons the note was rated not helpful |
| `rated_on_tweet_id` | Tweet seen by the rater (may differ from the note's `tweet_id`) |
| `rating_source_bucketed` | Bucketed channel where the rater encountered the note |
| `suggestion` / `suggestion_id` | Alternative note text suggested by the rater |

### `gold.fact_note_status_snapshots`

One row per scoring run snapshot. Grain: `(note_id, timestamp_minute_of_final_scoring_output)`. Partitioned by `snapshot_date_id`, clustered by `note_id`.

Each daily TSV reflects X's scoring algorithm output at that point in time. The ETL inserts new snapshots; existing ones are never updated. To find a note's current status, use the `v_current_note_status` view.

| Column | Description |
|---|---|
| `status_snapshot_sk` | ETL surrogate key |
| `note_id` | Natural key |
| `note_sk` | FK → `dim_notes.note_sk` |
| `note_author_participant_id` | Author's natural key |
| `author_user_sk` | FK → `dim_users.user_sk` |
| `snapshot_date_id` | DATE of this scoring snapshot — use for filtering in Power BI |
| `current_status` | `CURRENTLY_RATED_HELPFUL`, `CURRENTLY_RATED_NOT_HELPFUL`, `NEEDS_MORE_RATINGS` |
| `first_non_nmr_status` / `first_non_nmr_status_at` | First time the note left "Needs More Ratings" |
| `most_recent_non_nmr_status` / `latest_non_nmr_status_at` | Most recent non-NMR status |
| `locked_status` / `status_locked_at` | Whether the status is locked and when |
| `current_core_status` / `current_expansion_status` / `current_group_status` | Sub-model statuses |
| `current_decided_by` | Which model/group determined the current status |
| `current_multi_group_status` / `current_modeling_multi_group` | Multi-group model output |
| `timestamp_minute_of_final_scoring_output` | Minute-resolution scoring run time — natural dedup key with `note_id` |

### `gold.fact_note_requests`

One row per tweet flagged for note creation. Grain: `tweet_id`. Clustered by `tweet_id`.

This table is upserted daily via `MERGE ON tweet_id` — eligibility timestamps can change as a tweet moves through feed tiers, so existing rows are updated rather than duplicated.

Unlike the other fact tables, `fact_note_requests` has no foreign keys to `dim_notes` or `dim_users`. The source `batSignals` file does not include a contributor ID (we don't know who flagged the tweet), and `tweet_id` is an attribute on `dim_notes` rather than a primary key, so the logical join is `fact_note_requests.tweet_id = dim_notes.tweet_id` (one-to-many).

| Column | Description |
|---|---|
| `tweet_id` | Natural key — the tweet flagged for a note |
| `note_request_feed_eligible_at` | When this tweet became eligible for note requests in the main feed |
| `api_small_feed_eligible_at` | Eligibility time for the small API feed tier |
| `api_large_feed_eligible_at` | Eligibility time for the large API feed tier |
| `api_xl_feed_eligible_at` | Eligibility time for the XL API feed tier |
| `source_links` | JSON array of URLs from the tweet |
| `suggestions` | JSON array of suggested note texts from contributors |

---

## 05_gold_views.sql — BI Views (`birdwatch2025.gold`)

Pre-built views that flatten the star schema into analysis-ready datasets. Connect these directly to Power BI or Looker Studio.

| View | Grain | Description |
|---|---|---|
| `v_current_note_status` | One row per note | Latest scoring snapshot for each note — the go-to for "what is this note's status right now?" |
| `v_weekly_note_counts` | One row per (week, creator_type) | Note creation counts by week, split by `creator_type` — useful for AI vs Human trend analysis |
| `v_publication_funnel` | Single aggregate row | Top-level funnel: total notes written → rated → CRH / CRNH / NMR |
| `v_rater_lifecycle` | One row per SCD2 version per user | Full enrollment state history per contributor, ordered chronologically |
| `v_top_tweets_by_notes` | One row per tweet | Tweets ranked by number of current notes, with AI vs Human breakdown |
| `v_contributor_score_panel` | One row per (author, day) | Daily helpfulness ratings received per note author — useful for contributor scoring analysis |

**Notes on `v_current_note_status`:** This view applies `QUALIFY ROW_NUMBER() OVER (PARTITION BY note_id ORDER BY timestamp_minute_of_final_scoring_output DESC) = 1` to `fact_note_status_snapshots`. It is also used as a subquery by `v_publication_funnel`.

**Notes on `v_rater_lifecycle`:** This view reads directly from `dim_users` including all SCD2 versions (`is_current` is not filtered), giving the full enrollment state change history per contributor.
