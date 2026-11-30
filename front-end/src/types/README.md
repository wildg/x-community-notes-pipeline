# `src/types/`: shared types

One file, `communityNotes.ts`. It types the note-level slice (Explore Notes, Top Tweets), shared filter and chart types, and the AI/Human creator types used everywhere.

Types for the aggregate files live next to their loaders: `CorpusMeta`, `OverviewRow`, `LanguageRow` and `CorpusMetrics` in `services/corpusAggregateService.ts`, and `LanguageTopicSummary` in `services/languageTopicSummaryService.ts`.

## What is in `communityNotes.ts`

| Type | Meaning |
| --- | --- |
| `NoteClassification` | `'MISINFORMED_OR_POTENTIALLY_MISLEADING' \| 'NOT_MISLEADING'`. The author-selected label, not helpfulness status. |
| `ClassificationFilter` | `'ALL'` or a `NoteClassification`. Note the upper-case `'ALL'`; the aggregate pages use `'All'`. |
| `CREATOR_TYPES`, `CreatorType`, `CreatorFilter` | `['AI', 'Human']`, one of them, or `'All'`. |
| `TimeGranularity` | `'day' \| 'week' \| 'month'` for time series and period bars. |
| `SortField`, `SortDirection`, `SortConfig` | Explore table sorting. Includes `creatorType`, `lang` and `currentStatus`. `'summary'` sorts on the decoded text. |
| `RawCommunityNote` | One row of a `notes_recent` shard: `noteId`, `tweetId` (strings), `createdAt` (ISO UTC), `date` (`YYYY-MM-DD`), `classification`, `summary` (HTML-escaped), `creatorType`, `currentStatus` (NULL when missing from status history), `lang`. |
| `CommunityNote` | `RawCommunityNote` plus `decodedSummary`, `extractedUrls` and `timestampMs`. Built by `normalizeRawNote`. Everything after loading uses this type. |
| `NoteFilterState` | `startDate`, `endDate`, `classification`, `creatorType`, `searchQuery`. Dates are `YYYY-MM-DD` strings and compare as strings. The Overview page reuses it for its own filters. |
| `TimeSeriesPoint` | One bucket: `periodKey` (date, Monday of the ISO week, or `YYYY-MM`), display `label`, and counts per classification. |
| `ClassificationBreakdownItem` | One donut slice: label, short label, count, percent. |
| `DatasetBounds` | `minDate`, `maxDate`, `totalRecords`. Empty strings while loading. |
| `DatasetDescriptor` | Describes a note-level data source: `id`, `title`, `subtitle`, `sourceUrl` (the shard index), `isLimitedSample`, `sampleDisclaimer`. |
| `NotesDataSource` | Interface with `descriptor` and `loadNotes()`. The plug-in point for other sources (another JSON set, or an API later). |
| `ResearchDatasetContext` | Reserved for a future research-assistant (agent) integration. Not used anywhere yet. |
| `TopTweetsTimeWindow` | `'day' \| 'week' \| 'all'`. |
| `TweetNoteSummary` | One ranked tweet: `rank`, `tweetId`, counts per classification, first and last note date, and its `notes` (newest first). |

## Rules

- If the build script adds a column to the note shards, add it to `RawCommunityNote` and to the `columns` list in `local/build_dashboard_data.py`. `normalizeRawNote` spreads the raw row, so the field flows through without other changes.
- Note and tweet IDs stay strings. They exceed `Number.MAX_SAFE_INTEGER`.
