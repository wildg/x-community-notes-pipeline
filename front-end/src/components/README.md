# `src/components/`: pages and UI

One subfolder per page, plus `layout/` (navigation) and `common/` (shared pieces). Every component is a named export.

## Conventions

- **Two kinds of page.** Pages 1–3 (`overview/`, `explore/`, `top-tweets/`) are props-only: `App.tsx` passes them data and callbacks from `useCommunityNotes`. Pages 4–5 (`ai-human/`, `language-topic/`) load, validate and filter their own aggregate file inside the component and take no props. Do not pass hook data into pages 4–5 or aggregate data into pages 1–3.
- **No chart library.** Line and bar charts are hand-built SVG that measure their container with a `ResizeObserver` and redraw on resize. Simpler charts on pages 4–5 are styled `div`s (bar widths as percentages, the donut as a CSS `conic-gradient`).
- **Logic stays in services.** Components format numbers and lay out the page. Filtering, grouping and CSV building come from `../services/`.
- **Styling.** Tailwind classes with the `navy-*` theme colors. AI = teal, Human = blue, Potentially Misleading = amber, Not Misleading = sky. Icons from `lucide-react`.
- **Disclosure first.** Every page opens with a note saying what sample it shows and what it cannot claim. Keep this when editing a page.
- **Drawers** (`NoteDetailDrawer`, `TweetNotesDrawer`) are right-side overlays opened by row clicks. They copy IDs with `navigator.clipboard` and link the URLs found in note text (`target="_blank"`).

## `layout/`

| File | Role |
| --- | --- |
| `Sidebar.tsx` | Left navigation (fixed on desktop, drawer on mobile) and a "Dataset Scope" footer. Exports the `ActiveView` union, the list of page ids. The footer shows the 1,000-note sample bounds on pages 1–3 and a fixed "July 14–20, 2026 Research Extract" text on pages 4–5. |

To add a page, extend `ActiveView`, add an item to `navItems`, and update the footer's `ai-human`/`language-topic` checks if the new page has its own data. Then follow the steps in [`../README.md`](../README.md#adding-a-page).

## `common/`

Used by Overview and Explore only.

| File | Role |
| --- | --- |
| `FilterToolbar.tsx` | From/To date inputs (bounded by the data range), classification select, optional search box (`showSearch`), Reset button (shown only when `hasActiveFilters`), and a `rightSlot` for a page-specific button. Controlled: holds no state. |
| `SampleDisclosureBanner.tsx` | Blue note with the dataset disclaimer and "x / y notes active" or "n sample notes loaded". |

## `overview/` (page 1, note-level sample)

| File | Role |
| --- | --- |
| `OverviewPage.tsx` | Layout only: banner, `FilterToolbar` with an "Inspect N Notes" button that switches to Explore, KPI cards, time series (8 of 12 columns) and donut (4 of 12). |
| `KpiCards.tsx` | Four cards: total notes (with share of sample), Potentially Misleading, Not Misleading, unique tweets with notes per tweet. Shows skeletons while loading. |
| `NotesTimeSeriesChart.tsx` | SVG line/area chart of `TimeSeriesPoint[]`. Day/Week/Month buttons call `onGranularityChange`. A local series mode (All / Total / By Class) picks the lines; it is forced to Total when a classification filter is active. Has hover tooltips, "nice" y-axis ticks and thinned x labels on narrow screens. |
| `ClassificationDonutChart.tsx` | SVG donut (stroke-dasharray slices) with a legend. Clicking a slice or legend row calls `onSelectClassification`, which toggles the global classification filter. |

## `explore/` (page 2, note-level sample)

| File | Role |
| --- | --- |
| `ExploreNotesPage.tsx` | Banner, `FilterToolbar` with search and an "Export CSV" button (`triggerCsvDownload` on all filtered rows, not just the current page). Sortable table (note ID, tweet ID, creation date, classification, summary) with 25/50/100 rows per page. The page resets to 1 when rows, page size or sort change. Clicking a row opens the drawer. |
| `NoteDetailDrawer.tsx` | Full note: IDs with copy buttons, UTC timestamp, classification, decoded summary, and the URLs cited in it. |

## `top-tweets/` (page 3, note-level sample)

Ignores the shared filters. It takes `notes` and `bounds` and applies its own window.

| File | Role |
| --- | --- |
| `TopTweetsPage.tsx` | Day / Week / All Dates window with an anchor date (defaults to the last date) and prev/next buttons that step 1 or 7 days. Calls `resolveDateWindowRange` and `groupAndRankTweets`. Shows the bar chart (top 10) and a table (top 20), a CSV export of all ranked tweets, and a notice that rankings are sample-only. Clears the drawer if the window drops the selected tweet. |
| `TopTweetsBarChart.tsx` | SVG horizontal bars for the top 10 tweets, stacked by classification. Click selects a tweet. Shortens tweet IDs on narrow screens. |
| `TweetNotesDrawer.tsx` | All notes on the selected tweet, newest first, with copy buttons and cited URLs. |

## `ai-human/` (page 4, aggregate week)

| File | Role |
| --- | --- |
| `AiHumanPage.tsx` | Loads with `loadAiHumanSummary()` and sets filters to the file's period. Filters: from, to, creator type, classification. Shows total / AI / Human cards, Export CSV, and three panels. Shows an inline error if `from > to`. |

Helpers defined in the same file (not exported): `SummaryCard`, `Panel`, `CreatorDonut` (CSS conic-gradient), `DailyStackedBarChart` (div bars per day), `ClassificationComparison` (classification split for AI and for Human). Numbers use the `en-CA` locale.

## `language-topic/` (page 5, aggregate week)

| File | Role |
| --- | --- |
| `LanguageTopicPage.tsx` | Loads with `loadLanguageTopicSummary()`. Filters: from, to, creator type, language, topic; the language and topic options come from the file. Shows three stat cards (notes, number of languages, number of topics), top-10 language and topic bars split AI/Human, a daily bar chart, CSV export, and a method note. |

Helpers in the same file: `Panel`, `StatCard`, `RankedBars` (div bars, width relative to the top row, split AI/Human), `DayChart` (one bar per day in the range, including zero days, capped at 32). `languageNames` maps codes to names (unknown codes show upper-cased); `prettyTopic` turns `snake_case` into Title Case. Add a language name to `languageNames` when a new code appears.
