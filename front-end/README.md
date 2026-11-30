# Community Notes Research Dashboard (front-end)

A React + TypeScript + Vite app that shows Community Notes data to the research team. It reads static JSON files from `public/data/`. It has no backend, does not connect to BigQuery, and needs no API key.

This is the current prototype for Phase 2 Deliverable 4 (the React app). The scope document planned a different stack, described in [Known gaps](#known-gaps).

## Run it

The JSON files come from the Phase 2 exports. Build them first, from the repo root:

```bash
.venv/bin/python local/build_dashboard_data.py   # about 3 seconds; needs exports/ (see local/README.md)
```

Then:

```bash
cd front-end
npm install
npm run dev        # http://localhost:3000 (Vite picks another port if 3000 is busy)
npm run lint       # type check only: tsc --noEmit
npm run build      # production build into dist/
npm run preview    # serve dist/ locally
```

`node_modules/` and `dist/` are git-ignored at the repo root. Every file in `public/data/` is committed, including the 30-day note files (about 74 MB), so all five pages work from a fresh clone with just `npm install && npm run dev`. Rerun the build script only when the exports change, and commit the result only when the data really changes: each committed rebuild adds about 29 MB of compressed git history. If a page shows a "run the build script" message, a data file is missing.

## Pages

| # | Page (`ActiveView` id) | Data | What it shows |
| --- | --- | --- | --- |
| 1 | Overview (`overview`) | Full corpus | KPI cards (total, % AI, % rated helpful, % needing ratings), notes over time (day/week/month), classification donut |
| 2 | Explore Notes (`explore`) | Last 30 days of notes | Search, sort, paginated table with creator, language and status, note detail drawer, CSV export |
| 3 | Top Tweets (`top-tweets`) | Last 30 days of notes | Tweets ranked by note count in a day/week/all window, notes drawer, CSV export |
| 4 | AI vs. Human Analysis (`ai-human`) | Full corpus | AI/Human totals, share donut, weekly or monthly stacked bars, status and classification by creator type, CSV export |
| 5 | Language & Topic Analysis (`language-topic`) | Full corpus (languages) + July week (topics) | Top-10 languages and language trend over time; top-10 provisional topics and daily bars for the July week; CSV export |

## Data sets

```
exports/corpus_2026-11-04/ (3,288,947 notes, 2021-01-28 to 2026-11-05)
  + classification/language labels
    -> local/build_dashboard_data.py
       -> public/data/corpus_overview.json   -> Overview, AI vs. Human
       -> public/data/corpus_language.json   -> Language section of page 5
       -> public/data/notes_recent/          -> Explore Notes, Top Tweets (via useCommunityNotes)

exports/week_2026-07-14_2026-07-20/ (20,737 active notes)
  + classification/topic and language labels
    -> local/build_dashboard_data.py
       -> public/data/week_topics.json       -> Topic section of page 5
```

- **Corpus pages and the 30-day slice come from the same snapshot.** The slice is every note created on or after the snapshot date minus 30 days (2026-10-05 to 2026-11-05, 138,471 notes). It is a subset, not a sample, so its counts agree with the corpus pages for the same dates.
- **The topic section is the only week-based data.** Topics have only been run on the July week. Never add, compare or join week topic counts with corpus counts.
- Pages 1, 4 and 5 fetch and validate their own aggregate files. Each file is fetched once per page load and shared (`corpusAggregateService.ts`).
- Pages 2 and 3 use `useCommunityNotes`. It loads the note files only when one of those pages is first opened.

## Folder map

| Path | Role |
| --- | --- |
| `index.html` | HTML shell. Loads Google Fonts (Plus Jakarta Sans, IBM Plex Mono) and `src/main.tsx`. |
| `vite.config.ts` | React + Tailwind plugins, `@` alias to the `front-end/` root, AI Studio leftovers (see below). |
| `tsconfig.json` | Bundler-mode TS, `noEmit`. |
| `metadata.json` | AI Studio app metadata. Not read by the app. |
| `public/data/` | All data files. Written by `local/build_dashboard_data.py`. |
| [`src/`](src/README.md) | App source. Each folder has its own README. |

Source READMEs: [`src/`](src/README.md) · [`components/`](src/components/README.md) · [`services/`](src/services/README.md) · [`hooks/`](src/hooks/README.md) · [`types/`](src/types/README.md)

## Data files

The aggregate files use a columnar format: `{"meta": {...}, "columns": [...], "rows": [[...], ...]}`. `meta` holds `source`, `snapshot_date`, `generated_at`, `period_start`, `period_end`, `first_ai_date`, `total_notes` and `caveats`.

| File | Grain | Size | Git |
| --- | --- | --- | --- |
| `corpus_overview.json` | `date, creatorType, classification, status, count`. `status` is `NO_STATUS` for notes missing from status history. `classification` is `UNKNOWN` for the 2 source rows without one. | 12,502 rows, 1.0 MB | committed |
| `corpus_language.json` | `date, creatorType, lang, count` | 37,170 rows, 1.1 MB | committed |
| `week_topics.json` | `{totalNotes, periodStart, periodEnd, topicLabelsProvisional: true, topicNames, counts[{date, creatorType, language, topic, count}]}` | 1,492 rows, 0.1 MB | committed |
| `notes_recent/index.json` | `meta`, `columns` and the shard list `[{file, rows}]` | tiny | committed |
| `notes_recent/YYYY-MM.json` | `{columns, rows}`: `noteId, tweetId, createdAt, date, classification, summary, creatorType, currentStatus, lang`. IDs are strings (they exceed JS safe integers). No author IDs. | 74 MB total (`2026-10.json` is 63.5 MB, over GitHub's 50 MB warning size) | committed |

### Where the data comes from

- `exports/corpus_2026-11-04/` is built by `local/build_corpus.py` from the 2026-11-04 raw snapshot. It is current state only: no version history, and deleted notes are absent.
- `exports/week_2026-07-14_2026-07-20/` is built by `local/build_week.py`. Active notes are SCD2 rows with `is_current AND NOT is_deleted`.
- Language codes come from [`classification/language/`](../classification/language/README.md) (`note_language.parquet`, run on both the corpus and the week). `und` means undetermined.
- Topics come from [`classification/topic/`](../classification/topic/README.md) (`note_topics.parquet`, week only). They are provisional: the classifier is about 70% accurate and missed its quality gate.

### Checks

`local/build_dashboard_data.py` stops if any total disagrees with its source: corpus rows against `manifest.json`, language coverage of every corpus note, topic and language coverage of every active week note, and the note shard total.

The app checks again on load and shows an error if a file fails:

- `expandAggregate` (`corpusAggregateService.ts`): columns match, dates inside the period, creator is AI or Human, counts are positive integers, no duplicate keys, rows sum to `meta.total_notes`.
- `validateLanguageTopicSummary` (`languageTopicSummaryService.ts`): `topicLabelsProvisional` is `true`, no duplicate keys, counts are positive integers, rows sum to `totalNotes`.
- `JsonNotesDataSource` (`notesDataService.ts`): every shard has the index's columns and row count.

To use a newer snapshot, build a new corpus with `local/build_corpus.py`, label it with `classification/language/classify.py`, and pass `--corpus exports/corpus_<date>` to the build script.

## Styling

Tailwind v4, configured in `src/index.css` with an `@theme` block. Custom colors are `navy-50` to `navy-950`. AI is teal, Human is blue, Potentially Misleading is amber (`#b45309`), Not Misleading is sky (`#0369a1`). Icons come from `lucide-react`. There is no chart library: every chart is hand-built SVG or styled `div`s.

## Data quality and research limitations

- AI/Human is an enrollment-derived research label (`user_enrollment.enrollmentState = 'apiEarnedIn'`), not independent proof of authorship. In the corpus it is the author's enrollment on the snapshot date, not at the time of writing.
- The first AI-labeled note is from 2025-09-02. Earlier periods are Human only.
- Status is the note's status on the snapshot date. Newer notes have had less time to collect ratings, so compare like-for-like date ranges.
- Topic labels are provisional and cover only the July week. Treat topic charts as exploratory.
- Language labels are inferred. The aggregate files have no per-note reliability, so no confidence cutoff is applied.
- `und` (undetermined language) and `unclear` (topic) count toward totals.
- Classification is the author-selected label, not the final Community Notes helpfulness status.

## Quick checks

- Overview (no filters): 3,288,947 notes. 11.0% AI (360,711). 8.5% rated helpful. 80.5% needing ratings.
- AI vs. Human (default range, from 2025-09-01): 1,286,133 notes. Creator type = AI: 360,711 over all dates.
- Language section (no filters): 3,288,947 notes, 88 codes. English 2,122,205.
- Topic section (no filters): 20,737 notes. AI 8,163. English 14,673. Sports 3,166.
- Explore Notes: 138,471 notes, 2026-10-05 to 2026-11-05. Creator type = AI: 62,636.

## Verification status

On 2026-11-24, `npm run lint` and `npm run build` passed (Vite 8.3.8). The service code was run in Node against the dev server, and every quick-check number above matched the build script. The pages have not been click-tested in a browser since the move to corpus data. Vite warns that `vite.config.ts` uses `__dirname`; this is harmless today. No automated tests exist.

## Known gaps

- **Large first load on Explore and Top Tweets.** The 30-day slice is about 74 MB of JSON, fetched once per page load. Use `--recent-days` on the build script for a smaller window.
- **Unused dependencies.** `@google/genai`, `express`, `dotenv`, `motion` and `tsx` are in `package.json` but never imported. They came from the AI Studio template. The `clean` script also removes a `server.js` that does not exist.
- **AI Studio leftovers in `vite.config.ts`.** The `DISABLE_HMR` switch and the plugin that copies `src/assets/` into `dist/` (there is no `src/assets/`). Harmless.
- **No router, no URL state.** `App.tsx` switches pages with `useState`. Filters reset when the page reloads.
- **No tests.**
- **Different from the planned stack.** `Documents/Phase2_Revised_Scope_and_Approach.md` §6 (local only; `Documents/` is git-ignored) planned an `app/` folder with TanStack Query, React Router, Recharts, MUI, Mock Service Worker, a `metrics.yaml` catalog and an `/api` contract. This prototype uses none of them.
