# `src/services/`: data loading and computation

Plain TypeScript, no React. Each service fetches one JSON file from `public/`, checks it, and exposes pure functions that filter, aggregate and export it. Components and the hook call these; nothing here calls back into the UI (except creating a temporary `<a>` to trigger a CSV download).

| File | Data file | Used by |
| --- | --- | --- |
| `notesDataService.ts` | `/assets/aistudio/community_notes_sample_1000_3ac91e43.json` | `hooks/useCommunityNotes.ts`, Explore page |
| `topTweetsService.ts` | none (works on loaded notes) | Top Tweets page |
| `aiHumanSummaryService.ts` | `/data/community_notes_dashboard_summary.json` | AI vs. Human page |
| `languageTopicSummaryService.ts` | `/data/community_notes_language_topic_summary.json` | Language & Topic page |

The first two serve the note-level sample (pages 1–3). The last two serve the July 14–20 aggregate week (pages 4–5). Keep these groups apart; see [`../../README.md`](../../README.md#two-data-paths-that-must-not-be-mixed).

## `notesDataService.ts`

Loading:

- `PRIMARY_SAMPLE_DESCRIPTOR` describes the 1,000-note sample, including the disclaimer text shown in the banner.
- `DATASET_REGISTRY` lists available note-level datasets. It has one entry. Add a `DatasetDescriptor` here to register another file.
- `JsonNotesDataSource` implements `NotesDataSource`: fetches `sourceUrl`, requires a JSON array, and maps each row through `normalizeRawNote`. `createNotesDataSource` is the factory. A future API-backed source would implement the same interface.
- `normalizeRawNote` decodes HTML entities (`decodeHtmlEntities`, a fixed list: `&quot;`, `&amp;`, `&lt;`, `&gt;`, `&commat;`, `&apos;`, `&#39;`, `&#x27;`, `&nbsp;`), pulls URLs out of the text (`extractUrls`, trailing punctuation removed, deduplicated), and parses `createdAt` into `timestampMs` (0 if invalid).

Computation (all take `CommunityNote[]`):

- `computeDatasetBounds`: min and max `date`, and row count.
- `filterNotes`: date range (inclusive, string compare), classification, and case-insensitive search over note ID, tweet ID and decoded summary.
- `sortNotes`: returns a sorted copy.
- `computeOverviewMetrics`, `computeClassificationBreakdown`: KPI and donut numbers.
- `computeTimeSeries`: buckets by day, ISO week (Monday start, UTC) or month, sorted by key, with display labels.

Formatting and export:

- `formatClassificationLabel`, `formatUtcTimestamp` (`YYYY-MM-DD HH:MM UTC`).
- `buildNotesCsv` / `triggerCsvDownload`: columns `noteId, tweetId, createdAt, date, classification, summary` (decoded), UTF-8 BOM, file `community_notes_filtered_<today>.csv`.

## `topTweetsService.ts`

- `resolveDateWindowRange(mode, anchorDate, bounds)`: `'all'` = full range; `'day'` = the anchor date; `'week'` = 7 days ending on the anchor. Clamped to the data bounds.
- `shiftAnchorDate`, `clampDateToBounds`: move the anchor by ±1 or ±7 days without leaving the bounds.
- `groupAndRankTweets(notes, start, end)`: filters by date, groups by `tweetId`, and ranks by note count, then latest note time, then tweet ID. Each `TweetNoteSummary` carries its notes, newest first.
- `buildTopTweetsCsv` / `triggerTopTweetsCsvDownload`: one row per ranked tweet with the window mode and dates. File `top_tweets_<mode>_<window>.csv`.

## `aiHumanSummaryService.ts`

Defines its own types: `CreatorType` (`'AI' | 'Human'`), `DailyCountRow` (`date, creator_type, classification, count`), `AiHumanSummary`, `SummaryFilters` (`from, to, creator, classification`, with `'All'` as the no-filter value).

- `loadAiHumanSummary()`: fetches and runs `isAiHumanSummary`. Throws on HTTP error or failed validation.
- `isAiHumanSummary` checks: counts are safe non-negative integers; `periodStart <= periodEnd`; each row's date is inside the period; creator and classification are known values; no duplicate `(date, creator_type, classification)`; row sums match `creatorCounts.AI`, `creatorCounts.Human` and `totalNotes`.
- `filterSummaryRows`: returns `[]` if `from > to`.
- `sumByCreator`, `sumByClassification`: totals for the cards and charts.
- `exportSummaryCsv`: `date, creator_type, classification, count`. File `community_notes_ai_human_filtered_summary.csv`.

## `languageTopicSummaryService.ts`

Defines its own types: `LanguageTopicRow` (`date, creatorType, language, topic, count`), `LanguageTopicSummary`, `LanguageTopicFilters` (`from, to, creatorType, language, topic`; `'All'` = no filter).

- `loadLanguageTopicSummary()`: fetches and runs `validateLanguageTopicSummary`.
- `validateLanguageTopicSummary` checks: `topicLabelsProvisional === true` (the file must say the topics are provisional); each row's date is in the period; creator is `AI` or `Human`; language and topic are non-empty; counts are positive integers; no duplicate `(date, creatorType, language, topic)`; row sum equals `totalNotes`.
- `filterLanguageTopicRows`: returns `[]` if a date is missing or `from > to`.
- `groupCount(rows, 'language' | 'topic' | 'date')`: totals per key with an AI/Human split. Unsorted; the page sorts.
- `downloadLanguageTopicCsv`: `date, creatorType, language, topic, count`. File `community_notes_language_topic_filtered.csv`.

## Known duplication

- Each service has its own CSV escape and download code. The aggregate exporters do not quote cells, which is safe only because their values never contain commas or quotes.
- `CreatorType` is defined in both aggregate services, and `ClassificationFilter` exists in both `types/communityNotes.ts` (`'ALL'`) and `aiHumanSummaryService.ts` (`'All'`). Import from the service the page already uses.
