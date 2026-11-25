# Community Notes Research Dashboard (front-end)

A React + TypeScript + Vite app that shows Community Notes data to the research team. It reads static JSON files from `public/`. It has no backend, does not connect to BigQuery, and needs no API key.

This is the current prototype for Phase 2 Deliverable 4 (the React app). The scope document planned a different stack, described in [Known gaps](#known-gaps).

## Run it

```bash
cd front-end
npm install
npm run dev        # http://localhost:3000 (Vite picks another port if 3000 is busy)
npm run lint       # type check only: tsc --noEmit
npm run build      # production build into dist/
npm run preview    # serve dist/ locally
```

`node_modules/` and `dist/` are git-ignored at the repo root.

## Pages

| # | Page (`ActiveView` id) | Data | What it shows |
| --- | --- | --- | --- |
| 1 | Overview (`overview`) | 1,000-note sample | KPI cards, notes over time (day/week/month), classification donut |
| 2 | Explore Notes (`explore`) | 1,000-note sample | Search, sort, paginated table, note detail drawer, CSV export |
| 3 | Top Tweets (`top-tweets`) | 1,000-note sample | Tweets ranked by note count in a day/week/all window, notes drawer, CSV export |
| 4 | AI vs. Human Analysis (`ai-human`) | July 14–20 aggregate | AI/Human totals, share donut, daily stacked bars, classification by creator type, CSV export |
| 5 | Language & Topic Analysis (`language-topic`) | July 14–20 aggregate | Top-10 languages and topics split by AI/Human, daily bars, CSV export |

## Two data paths that must not be mixed

The pages use two unrelated data sets with different sampling frames. Never add, compare or join numbers across them.

```
Path A: note-level sample (pages 1–3)
  public/assets/aistudio/community_notes_sample_1000_3ac91e43.json
    -> services/notesDataService.ts   (fetch, decode, normalize)
    -> hooks/useCommunityNotes.ts      (filters, sort, metrics; called once in App.tsx)
    -> props into OverviewPage / ExploreNotesPage / TopTweetsPage

Path B: aggregate research week (pages 4–5)
  public/data/community_notes_dashboard_summary.json
    -> services/aiHumanSummaryService.ts       -> AiHumanPage (loads its own data)
  public/data/community_notes_language_topic_summary.json
    -> services/languageTopicSummaryService.ts -> LanguageTopicPage (loads its own data)
```

Path B pages do not use the hook. They fetch, validate and filter inside the page component.

## Folder map

| Path | Role |
| --- | --- |
| `index.html` | HTML shell. Loads Google Fonts (Plus Jakarta Sans, IBM Plex Mono) and `src/main.tsx`. |
| `vite.config.ts` | React + Tailwind plugins, `@` alias to the `front-end/` root, AI Studio leftovers (see below). |
| `tsconfig.json` | Bundler-mode TS, `noEmit`. |
| `metadata.json` | AI Studio app metadata. Not read by the app. |
| `public/data/` | Aggregate JSON for pages 4–5. |
| `public/assets/aistudio/` | Note-level sample JSON for pages 1–3. |
| [`src/`](src/README.md) | App source. Each folder has its own README. |

Source READMEs: [`src/`](src/README.md) · [`components/`](src/components/README.md) · [`services/`](src/services/README.md) · [`hooks/`](src/hooks/README.md) · [`types/`](src/types/README.md)

## Data files

| File | Shape | Size |
| --- | --- | --- |
| `public/assets/aistudio/community_notes_sample_1000_3ac91e43.json` | Array of `{noteId, tweetId, authorId, createdAt, date, classification, summary}` | 1,000 notes, 2026-02-05 → 2026-11-13. All rows share one `authorId`. |
| `public/data/community_notes_dashboard_summary.json` | `{totalNotes, creatorCounts{AI,Human}, periodStart, periodEnd, dailyCounts[{date, creator_type, classification, count}]}` | 21 rows, 20,737 notes |
| `public/data/community_notes_language_topic_summary.json` | `{totalNotes, periodStart, periodEnd, topicLabelsProvisional: true, counts[{date, creatorType, language, topic, count}]}` | 1,492 rows, 20,737 notes |

The two aggregate files use different key styles: `creator_type` in one, `creatorType` in the other.

### Where the data comes from

- The July 14–20 week is the Phase 2 week export in `exports/week_2026-07-14_2026-07-20/` (git-ignored), built by `local/build_week.py`.
- Language codes come from [`classification/language/`](../classification/language/README.md) (`note_language.parquet`). `und` means undetermined.
- Topics come from [`classification/topic/`](../classification/topic/README.md) (`note_topics.parquet`). They are provisional: the classifier is about 70% accurate and missed its quality gate.
- No script in this repo writes these JSON files yet. They were produced outside the repo.

### Replacing a data file

Keep the file name and shape. Pages 4–5 run a validator on load and show an error if it fails:

- `isAiHumanSummary` (`src/services/aiHumanSummaryService.ts`): every row date inside `periodStart..periodEnd`, no duplicate `(date, creator_type, classification)`, counts are non-negative integers, row sums equal `creatorCounts` and `totalNotes`.
- `validateLanguageTopicSummary` (`src/services/languageTopicSummaryService.ts`): `topicLabelsProvisional` must be `true`, no duplicate `(date, creatorType, language, topic)`, counts are positive integers, row sum equals `totalNotes`.

Page 1–3 data has no validator beyond "is a JSON array". To add another note-level file, add a `DatasetDescriptor` to `DATASET_REGISTRY` in `src/services/notesDataService.ts`.

## Styling

Tailwind v4, configured in `src/index.css` with an `@theme` block. Custom colors are `navy-50` to `navy-950`. AI is teal, Human is blue, Potentially Misleading is amber (`#b45309`), Not Misleading is sky (`#0369a1`). Icons come from `lucide-react`. There is no chart library: every chart is hand-built SVG or styled `div`s.

## Data quality and research limitations

- Counts describe only these samples. They are never claims about all Community Notes activity.
- AI/Human is an enrollment-derived research label (`user_enrollment.enrollmentState = 'apiEarnedIn'`), not independent proof of authorship.
- Topic labels are provisional. Treat topic charts as exploratory, not publication-ready.
- Language labels are inferred. The aggregate file has no per-note reliability, so no confidence cutoff is applied.
- `und` (undetermined language) and `unclear` (topic) count toward totals.
- The language/topic file holds counts only. There is no note text, rating or tweet content, and no drill-down.
- On pages 1–3, classification is the author-selected label, not the final Community Notes helpfulness status.
- The 1,000-note sample comes from a single author, so it says nothing about the AI/Human split.

## Quick checks

- Overview shows 1,000 notes.
- AI vs. Human (no filters): 20,737 total, 8,163 AI, 12,574 Human.
- Language & Topic (no filters): 20,737 notes. English 14,673. Sports 3,166.
- Language & Topic, Creator type = AI: 8,163. Language = English: 14,673. Reset returns 20,737.
- Language & Topic CSV export saves `community_notes_language_topic_filtered.csv`.

## Verification status

On 2026-11-23, `npm run lint` and `npm run build` both passed (Vite 8.3.8). Vite warns that `vite.config.ts` uses `__dirname`; this is harmless today. No automated tests exist, and the UI has not been click-tested since the move into this repo.

## Known gaps

- **Unused dependencies.** `@google/genai`, `express`, `dotenv`, `motion` and `tsx` are in `package.json` but never imported. They came from the AI Studio template. The `clean` script also removes a `server.js` that does not exist.
- **AI Studio leftovers in `vite.config.ts`.** The `DISABLE_HMR` switch and the plugin that copies `src/assets/` into `dist/` (there is no `src/assets/`). Harmless.
- **No router, no URL state.** `App.tsx` switches pages with `useState`. Filters reset when the page reloads.
- **No tests.**
- **Different from the planned stack.** `Documents/Phase2_Revised_Scope_and_Approach.md` §6 (local only; `Documents/` is git-ignored) planned an `app/` folder with TanStack Query, React Router, Recharts, MUI, Mock Service Worker, a `metrics.yaml` catalog and an `/api` contract. This prototype uses none of them.
