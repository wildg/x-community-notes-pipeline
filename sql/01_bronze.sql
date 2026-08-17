-- Bronze layer: raw ingestion tables
-- All source columns stored as STRING (no type coercion at ingest)
-- WRITE_APPEND only — bronze is never truncated
-- Partitioned by _data_date (derived from GCS prefix)
--
-- Run: bq mk --dataset birdwatch2025:bronze

CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.notes` (
    noteId                                  STRING,
    noteAuthorParticipantId                 STRING,
    createdAtMillis                         STRING,
    tweetId                                 STRING,
    classification                          STRING,
    believable                              STRING,
    harmful                                 STRING,
    validationDifficulty                    STRING,
    misleadingOther                         STRING,
    misleadingFactualError                  STRING,
    misleadingManipulatedMedia              STRING,
    misleadingOutdatedInformation           STRING,
    misleadingMissingImportantContext       STRING,
    misleadingUnverifiedClaimAsFact         STRING,
    misleadingSatire                        STRING,
    notMisleadingOther                      STRING,
    notMisleadingFactuallyCorrect           STRING,
    notMisleadingOutdatedButNotWhenWritten  STRING,
    notMisleadingClearlySatire              STRING,
    notMisleadingPersonalOpinion            STRING,
    trustworthySources                      STRING,
    summary                                 STRING,
    isMediaNote                             STRING,
    isCollaborativeNote                     STRING,
    _gcs_prefix                             STRING,
    _data_date                              DATE,
    _load_timestamp                         TIMESTAMP,
    _source_filename                        STRING
)
PARTITION BY _data_date
CLUSTER BY noteId;

CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.ratings` (
    noteId                                  STRING,
    raterParticipantId                      STRING,
    createdAtMillis                         STRING,
    version                                 STRING,
    agree                                   STRING,
    disagree                                STRING,
    helpful                                 STRING,
    notHelpful                              STRING,
    helpfulnessLevel                        STRING,
    helpfulOther                            STRING,
    helpfulInformative                      STRING,
    helpfulClear                            STRING,
    helpfulEmpathetic                       STRING,
    helpfulGoodSources                      STRING,
    helpfulUniqueContext                    STRING,
    helpfulAddressesClaim                   STRING,
    helpfulImportantContext                 STRING,
    helpfulUnbiasedLanguage                 STRING,
    notHelpfulOther                         STRING,
    notHelpfulIncorrect                     STRING,
    notHelpfulSourcesMissingOrUnreliable    STRING,
    notHelpfulOpinionSpeculationOrBias      STRING,
    notHelpfulMissingKeyPoints              STRING,
    notHelpfulOutdated                      STRING,
    notHelpfulHardToUnderstand              STRING,
    notHelpfulArgumentativeOrBiased         STRING,
    notHelpfulOffTopic                      STRING,
    notHelpfulSpamHarassmentOrAbuse         STRING,
    notHelpfulIrrelevantSources             STRING,
    notHelpfulOpinionSpeculation            STRING,
    notHelpfulNoteNotNeeded                 STRING,
    ratedOnTweetId                          STRING,
    ratingSourceBucketed                    STRING,
    suggestion                              STRING,
    suggestionId                            STRING,
    _gcs_prefix                             STRING,
    _data_date                              DATE,
    _load_timestamp                         TIMESTAMP,
    _source_filename                        STRING
)
PARTITION BY _data_date
CLUSTER BY noteId, raterParticipantId;

CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.note_status_history` (
    noteId                                          STRING,
    noteAuthorParticipantId                         STRING,
    createdAtMillis                                 STRING,
    timestampMillisOfFirstNonNMRStatus              STRING,
    firstNonNMRStatus                               STRING,
    timestampMillisOfCurrentStatus                  STRING,
    currentStatus                                   STRING,
    timestampMillisOfLatestNonNMRStatus             STRING,
    mostRecentNonNMRStatus                          STRING,
    timestampMillisOfStatusLock                     STRING,
    lockedStatus                                    STRING,
    timestampMillisOfRetroLock                      STRING,
    currentCoreStatus                               STRING,
    currentExpansionStatus                          STRING,
    currentGroupStatus                              STRING,
    currentDecidedBy                                STRING,
    currentModelingGroup                            STRING,
    timestampMillisOfMostRecentStatusChange         STRING,
    timestampMillisOfNmrDueToMinStableCrhTime       STRING,
    currentMultiGroupStatus                         STRING,
    currentModelingMultiGroup                       STRING,
    timestampMinuteOfFinalScoringOutput             STRING,
    timestampMillisOfFirstNmrDueToMinStableCrhTime  STRING,
    _gcs_prefix                                     STRING,
    _data_date                                      DATE,
    _load_timestamp                                 TIMESTAMP,
    _source_filename                                STRING
)
PARTITION BY _data_date
CLUSTER BY noteId;

CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.user_enrollment` (
    participantId                           STRING,
    enrollmentState                         STRING,
    successfulRatingNeededToEarnIn          STRING,
    timestampOfLastStateChange              STRING,
    timestampOfLastEarnOut                  STRING,
    modelingPopulation                      STRING,
    modelingGroup                           STRING,
    numberOfTimesEarnedOut                  STRING,
    _gcs_prefix                             STRING,
    _data_date                              DATE,
    _load_timestamp                         TIMESTAMP,
    _source_filename                        STRING
)
PARTITION BY _data_date
CLUSTER BY participantId;

CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.note_requests` (
    tweetId                                 STRING,
    noteRequestFeedEligibleAtMillis         STRING,
    apiSmallFeedEligibleAtMillis            STRING,
    apiLargeFeedEligibleAtMillis            STRING,
    apiXlFeedEligibleAtMillis               STRING,
    sourceLinks                             STRING,
    suggestions                             STRING,
    _gcs_prefix                             STRING,
    _data_date                              DATE,
    _load_timestamp                         TIMESTAMP,
    _source_filename                        STRING
)
PARTITION BY _data_date
CLUSTER BY tweetId;

-- Legacy batSignals format (data dates <= 2026-01-06): one row per user note
-- request. Incompatible grain with bronze.note_requests (per-tweet), so it is
-- preserved here raw and never feeds Silver/Gold.
CREATE TABLE IF NOT EXISTS `birdwatch2025.bronze.note_requests_legacy` (
    userId                                  STRING,
    tweetId                                 STRING,
    createdAtMillis                         STRING,
    sourceLink                              STRING,
    _gcs_prefix                             STRING,
    _data_date                              DATE,
    _load_timestamp                         TIMESTAMP,
    _source_filename                        STRING
)
PARTITION BY _data_date
CLUSTER BY tweetId;
