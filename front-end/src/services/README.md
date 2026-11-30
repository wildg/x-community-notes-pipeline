# `src/services/`: data loading and computation

Plain TypeScript, no React. Each loader fetches files from `public/data/`, checks them, and exposes pure functions that filter, aggregate and export. Components and the hook call these; nothing here calls back into the UI (except creating a temporary `<a>` to trigger a CSV download).

Every data file is written by `local/build_dashboard_data.py`. When a file is missing, Vite serves `index.html` instead, so the loaders treat a non-JSON response as "not built" and say to run the script.

| File | Data | Used by |
| --- | --- | --- |
| `corpusAggregateService.ts` | `corpus_overview.json`, `corpus_language.json` (full corpus) | Overview, AI vs. Human, Language section, `App.tsx` sidebar |
| `languageTopicSummaryService.ts` | `week_topics.json` (July week) | Topic section |
| `notesDataService.ts` | `notes_recent/index.json` + monthly shards (last 30 days) | `hooks/useCommunityNotes.ts`, Explore page |
| `topTweetsService.ts` | none (works on loaded notes) | Top Tweets page |
| `dateBuckets.ts` | none | Period keys and labels for every time chart |
| `labels.ts` | none | Display names for classification, status and language |

The corpus files and the 30-day slice come from the same snapshot. The week topic file does not; keep its counts apart. See [`../../README.md`](../../README.md#data-sets).

## `corpusAggregateService.ts`

Types: `CorpusMeta`, `OverviewRow` (`date, creatorType, classification, status, count`), `LanguageRow` (`date, creatorType, lang, count`), `CorpusAggregate<Row>`, `AggregateFilters` (`from, to, creatorType`, optional `classification`, `lang`; `'All'` means no filter), `CorpusMetrics`, `CreatorPeriod`.

- `loadCorpusOverview()`, `loadCorpusLanguage()`: fetch once per page load (memoized promise, cleared on failure so Retry works), then `expandAggregate`.
- `expandAggregate(payload, columns)`: turns `{meta, columns, rows}` into objects and checks it. Columns must match. Each row needs a date inside the period, creator `AI` or `Human`, a positive integer count, and a unique key. Rows must sum to `meta.total_notes`.
- `filterAggregateRows(rows, filters)`: returns `[]` if a date is missing or `from > to`.
- `sumBy(rows, field)`, `totalCount(rows)`.
- `computeCorpusMetrics(rows)`: totals, AI share, classification split, Currently Rated Helpful and Needs More Ratings shares. `computeClassificationBreakdown(metrics)` gives the donut slices.
- `computeTimeSeries(rows, granularity)`: `TimeSeriesPoint[]` for `NotesTimeSeriesChart`. Empty periods are left out.
- `bucketByCreator(rows, granularity, from, to)`: AI/Human totals per period, with empty periods filled with zeros (`periodKeysBetween`). Feeds `PeriodBarChart`.
- `exportAggregateCsv(rows, columns, filename)`. Values are codes and counts, so cells are not quoted.
- Constants: `MISLEADING`, `NOT_MISLEADING`, `STATUSES` (display order, including `NO_STATUS`).

## `languageTopicSummaryService.ts`

Types: `LanguageTopicRow` (`date, creatorType, language, topic, count`), `LanguageTopicSummary` (adds `topicNames` from `dim_topic`), `LanguageTopicFilters`.

- `loadLanguageTopicSummary()`: fetches `week_topics.json` and runs `validateLanguageTopicSummary`.
- `validateLanguageTopicSummary` checks: `topicLabelsProvisional === true`; `topicNames` present; each row's date in the period; creator `AI` or `Human`; non-empty language and topic; positive integer counts; no duplicate keys; rows sum to `totalNotes`.
- `filterLanguageTopicRows`, `groupCount(rows, 'language' | 'topic' | 'date')` (unsorted; the page sorts).
- `downloadLanguageTopicCsv`: file `community_notes_week_topics_filtered.csv`.

## `notesDataService.ts`

Loading:

- `RECENT_NOTES_DESCRIPTOR` describes the 30-day slice, including the disclaimer shown in the banner. `DATASET_REGISTRY` lists it; add a `DatasetDescriptor` to register another shard set.
- `JsonNotesDataSource.loadNotes()` reads the index at `sourceUrl`, fetches every shard in the same folder in parallel, checks each shard's columns and row count against the index, and maps rows through `normalizeRawNote`.
- `normalizeRawNote` decodes HTML entities (`decodeHtmlEntities`, a fixed list: `&quot;`, `&amp;`, `&lt;`, `&gt;`, `&commat;`, `&apos;`, `&#39;`, `&#x27;`, `&nbsp;`), pulls URLs out of the text (`extractUrls`), and parses `createdAt` into `timestampMs` (0 if invalid).

Computation and export:

- `computeDatasetBounds`, `filterNotes` (dates, classification, creator, search over note ID, tweet ID and decoded summary), `sortNotes` (returns a sorted copy).
- `formatUtcTimestamp` (`YYYY-MM-DD HH:MM UTC`).
- `buildNotesCsv` / `triggerCsvDownload`: `noteId, tweetId, createdAt, date, classification, creatorType, currentStatus, lang, summary` (decoded), UTF-8 BOM, file `community_notes_filtered_<today>.csv`.

## `topTweetsService.ts`

- `resolveDateWindowRange(mode, anchorDate, bounds)`: `'all'` = full range; `'day'` = the anchor date; `'week'` = 7 days ending on the anchor. Clamped to the data bounds.
- `shiftAnchorDate`, `clampDateToBounds`: move the anchor by ±1 or ±7 days without leaving the bounds.
- `groupAndRankTweets(notes, start, end)`: filters by date, groups by `tweetId`, and ranks by note count, then latest note time, then tweet ID.
- `buildTopTweetsCsv` / `triggerTopTweetsCsvDownload`: one row per ranked tweet. File `top_tweets_<mode>_<window>.csv`.

## `dateBuckets.ts` and `labels.ts`

- `getIsoWeekStart` (Monday, UTC), `periodKeyFor(date, granularity)`, `formatPeriodLabel(key, granularity)`. Week and day labels include a two-digit year because the corpus spans 2021 to 2026.
- `formatClassificationLabel`, `formatStatusLabel` (NULL and `NO_STATUS` → "No Status"), `languageName` and `formatLanguageLabel`. Language names come from `Intl.DisplayNames`, with overrides for `und` and `hbs`. Unknown codes fall back to the upper-cased code.

## Known duplication

- `notesDataService`, `topTweetsService` and the two aggregate services each have their own CSV download code.
- `CreatorType` and `ClassificationFilter` live in `types/`, but the aggregate pages use `'All'` where the note pages use `'ALL'`.
