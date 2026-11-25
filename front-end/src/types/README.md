# `src/types/`: shared types

One file, `communityNotes.ts`. It types the **note-level sample** (pages 1–3) and the hook and services around it.

The aggregate pages (AI vs. Human, Language & Topic) do **not** use these types. Their types live next to their loaders in `services/aiHumanSummaryService.ts` and `services/languageTopicSummaryService.ts`.

## What is in `communityNotes.ts`

| Type | Meaning |
| --- | --- |
| `NoteClassification` | `'MISINFORMED_OR_POTENTIALLY_MISLEADING' \| 'NOT_MISLEADING'`. The author-selected label, not helpfulness status. |
| `ClassificationFilter` | `'ALL'` or a `NoteClassification`. Note the upper-case `'ALL'`; the aggregate services use `'All'`. |
| `TimeGranularity` | `'day' \| 'week' \| 'month'` for the Overview time series. |
| `SortField`, `SortDirection`, `SortConfig` | Explore table sorting. `'summary'` sorts on the decoded text. |
| `RawCommunityNote` | One row of the sample JSON as stored: `noteId`, `tweetId`, `authorId`, `createdAt` (ISO UTC), `date` (`YYYY-MM-DD`), `classification`, `summary` (HTML-escaped). |
| `CommunityNote` | `RawCommunityNote` plus `decodedSummary`, `extractedUrls` and `timestampMs`. Built by `normalizeRawNote`. Everything after loading uses this type. |
| `NoteFilterState` | `startDate`, `endDate`, `classification`, `searchQuery`. Dates are `YYYY-MM-DD` strings and compare as strings. |
| `OverviewMetrics` | KPI numbers: totals, counts and percents per classification, unique tweets, notes per tweet. |
| `TimeSeriesPoint` | One bucket: `periodKey` (date, Monday of the ISO week, or `YYYY-MM`), display `label`, and counts. |
| `ClassificationBreakdownItem` | One donut slice: label, short label, count, percent. |
| `DatasetBounds` | `minDate`, `maxDate`, `totalRecords` of the loaded notes. Empty strings while loading. |
| `DatasetDescriptor` | Describes a note-level data file: `id`, `title`, `subtitle`, `sourceUrl`, `isLimitedSample`, `sampleDisclaimer`. |
| `NotesDataSource` | Interface with `descriptor` and `loadNotes()`. The plug-in point for other sources (another JSON file, or an API later). |
| `ResearchDatasetContext` | Reserved for a future research-assistant (agent) integration. Not used anywhere yet. |
| `TopTweetsTimeWindow` | `'day' \| 'week' \| 'all'`. |
| `TweetNoteSummary` | One ranked tweet: `rank`, `tweetId`, counts per classification, first and last note date, and its `notes` (newest first). |

## Rules

- Add a type here only if pages 1–3, the hook, or `notesDataService`/`topTweetsService` use it.
- If the sample JSON gains a field, add it to `RawCommunityNote`. `normalizeRawNote` spreads the raw row, so the field flows through without other changes.
