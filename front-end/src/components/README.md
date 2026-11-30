# `src/components/`: pages and UI

One subfolder per page, plus `layout/` (navigation) and `common/` (shared pieces). Every component is a named export.

## Conventions

- **Two kinds of page.**
  - Corpus pages (`overview/`, `ai-human/`, `language-topic/`) load, validate and filter their own aggregate files inside the component. They take no data props. Loaders are memoized in `corpusAggregateService.ts`, so pages that share a file fetch it once.
  - Note-level pages (`explore/`, `top-tweets/`) are props-only: `App.tsx` passes them data and callbacks from `useCommunityNotes` (the last 30 days of notes).
- **Keep data sets apart.** The topic section of `language-topic/` uses the July week. Never combine its counts with corpus counts.
- **No chart library.** The Overview line chart and the Top Tweets bar chart are hand-built SVG that measure their container with a `ResizeObserver`. The other charts are styled `div`s (bar widths and heights as percentages; the AI/Human donut is a CSS `conic-gradient`).
- **Logic stays in services.** Components format numbers and lay out the page. Filtering, grouping, labels and CSV building come from `../services/`.
- **Styling.** Tailwind classes with the `navy-*` theme colors. AI = teal, Human = blue, Potentially Misleading = amber, Not Misleading = sky. Icons from `lucide-react`.
- **Disclosure first.** Every page opens with a note saying what data it shows and what it cannot claim. Keep this when editing a page.
- **Drawers** (`NoteDetailDrawer`, `TweetNotesDrawer`) are right-side overlays opened by row clicks. They copy IDs with `navigator.clipboard` and link the URLs found in note text (`target="_blank"`).

## `layout/`

| File | Role |
| --- | --- |
| `Sidebar.tsx` | Left navigation (fixed on desktop, drawer on mobile) and a "Dataset Scope" footer. Exports the `ActiveView` union (the list of page ids) and the `DatasetScope` type. The footer shows whatever `DatasetScope` `App.tsx` passes for the active page. |

To add a page, extend `ActiveView` and add an item to `navItems`. Then follow the steps in [`../README.md`](../README.md#adding-a-page).

## `common/`

| File | Role | Used by |
| --- | --- | --- |
| `FilterToolbar.tsx` | From/To date inputs (bounded by the data range), classification select, optional creator select (shown when `onCreatorTypeChange` is passed), optional search box (`showSearch`), Reset button (shown only when `hasActiveFilters`), and a `rightSlot` for a page-specific button. Controlled: holds no state. | Overview, Explore |
| `SampleDisclosureBanner.tsx` | Blue note with a heading, the disclaimer, and "x / y notes active" or "n {loadedLabel}". | Overview, Explore |
| `PeriodBarChart.tsx` | Stacked AI/Human bars per period (`CreatorPeriod[]` from `bucketByCreator`) with a Week/Month toggle. Hides value labels and thins axis labels when there are many bars. | AI vs. Human, Language section |

## `overview/` (page 1, full corpus)

| File | Role |
| --- | --- |
| `OverviewPage.tsx` | Loads `loadCorpusOverview()` and holds its own `NoteFilterState` (dates, classification, creator). Shows the banner, `FilterToolbar` with a "Browse Recent Notes" button that switches to Explore, KPI cards, time series (8 of 12 columns) and donut (4 of 12). Default granularity is month. Has its own error panel with Retry. |
| `KpiCards.tsx` | Four cards from `CorpusMetrics`: total notes (with share of corpus), AI-written share, Currently Rated Helpful, Needs More Ratings. Shows skeletons while loading. |
| `NotesTimeSeriesChart.tsx` | SVG line/area chart of `TimeSeriesPoint[]`. Day/Week/Month buttons call `onGranularityChange`. A local series mode (All / Total / By Class) picks the lines; it is forced to Total when a classification filter is active. Point markers appear only when there are 45 points or fewer. |
| `ClassificationDonutChart.tsx` | SVG donut (stroke-dasharray slices) with a legend. Clicking a slice or legend row toggles the classification filter. |

## `explore/` (page 2, last 30 days)

| File | Role |
| --- | --- |
| `ExploreNotesPage.tsx` | Banner, `FilterToolbar` with search, creator filter and an "Export CSV" button (`triggerCsvDownload` on all filtered rows, not just the current page). Sortable table: note ID, tweet ID, date, classification, creator, language code (name on hover), status, summary. 25/50/100 rows per page. The page resets to 1 when rows, page size or sort change. Clicking a row opens the drawer. |
| `NoteDetailDrawer.tsx` | Full note: IDs with copy buttons, UTC timestamp, classification, creator type, language name, status, decoded summary, cited URLs, and the raw classification and status values. |

## `top-tweets/` (page 3, last 30 days)

Ignores the shared filters. It takes `notes` and `bounds` and applies its own window.

| File | Role |
| --- | --- |
| `TopTweetsPage.tsx` | Day / Week / All Dates window with an anchor date (defaults to the last date) and prev/next buttons that step 1 or 7 days. Calls `resolveDateWindowRange` and `groupAndRankTweets`. Shows the bar chart (top 10) and a table (top 20), a CSV export of all ranked tweets, and a notice that rankings cover only the recent window. |
| `TopTweetsBarChart.tsx` | SVG horizontal bars for the top 10 tweets, stacked by classification. Click selects a tweet. Shortens tweet IDs on narrow screens. |
| `TweetNotesDrawer.tsx` | All notes on the selected tweet, newest first, with copy buttons and cited URLs. |

## `ai-human/` (page 4, full corpus)

| File | Role |
| --- | --- |
| `AiHumanPage.tsx` | Loads `loadCorpusOverview()`. The default range starts on the first day of the month of `meta.first_ai_date`; an "All dates" button widens it. Filters: from, to, creator, classification. Shows total / AI / Human cards, CSV export, the share donut, `PeriodBarChart` (week or month), and status and classification splits per creator. |

Helpers in the same file (not exported): `SummaryCard`, `Panel`, `CreatorDonut`, `StatusComparison` (Rated Helpful, Rated Not Helpful, Needs More Ratings, No Status), `ClassificationComparison`. Numbers use the `en-CA` locale.

## `language-topic/` (page 5, corpus languages + week topics)

| File | Role |
| --- | --- |
| `LanguageTopicPage.tsx` | A banner, then two sections with separate filters and data, then a method note. |

- `CorpusLanguageSection` loads `loadCorpusLanguage()`. Filters: from, to, creator, language. It shows stat cards (notes, number of languages, share `und`), top-10 language bars split AI/Human, `PeriodBarChart`, and CSV export.
- `WeekTopicSection` loads `loadLanguageTopicSummary()` (`week_topics.json`). Filters: from, to, creator, language, topic. It shows stat cards, top-10 topic bars, a daily `DayChart` and CSV export. Topic names come from the file's `topicNames` (from `dim_topic`), falling back to Title Case.
- Other helpers: `Panel`, `StatCard`, `SectionHeading`, `RankedBars`. Language names come from `formatLanguageLabel` in `services/labels.ts`.
