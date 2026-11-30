# `src/`: app source

Start here to find where something lives. The project-level README is [`../README.md`](../README.md).

## Entry points

| File | Role |
| --- | --- |
| `main.tsx` | Mounts `<App />` into `#root` and imports `index.css`. |
| `App.tsx` | The app shell. Holds `activeView` state, renders the `Sidebar`, the sticky header (breadcrumb, title, tab switcher) and the active page. Calls `useCommunityNotes(enabled)` for the note-level pages and loads corpus metadata for the sidebar's "Dataset Scope" box. |
| `index.css` | Tailwind v4 import, `@theme` tokens (fonts, `navy-*` colors) and base styles. |

## Folders

| Folder | Holds | README |
| --- | --- | --- |
| `types/` | Shared types: notes, filters, chart points, creator types | [types/README.md](types/README.md) |
| `services/` | Data loading, validation, filtering, aggregation, labels and CSV export. Pure functions, no React. | [services/README.md](services/README.md) |
| `hooks/` | `useCommunityNotes`, the state hook for Explore Notes and Top Tweets | [hooks/README.md](hooks/README.md) |
| `components/` | One subfolder per page, plus `layout/` and `common/` | [components/README.md](components/README.md) |

Imports go one way: `types` ← `services` ← `hooks` ← `components` ← `App.tsx`. Services never import React or components.

## How `App.tsx` picks a page

There is no router. `activeView` is a `useState<ActiveView>` (the union is exported from `components/layout/Sidebar.tsx`). A nested ternary maps it to a page:

| `activeView` | Page | Data |
| --- | --- | --- |
| `overview` | `OverviewPage` | Loads `corpus_overview.json` itself |
| `explore` | `ExploreNotesPage` | Props from `useCommunityNotes` (30-day note slice) |
| `top-tweets` | `TopTweetsPage` | `notes` and `bounds` from `useCommunityNotes`; it applies its own date window |
| `ai-human` | `AiHumanPage` | Loads `corpus_overview.json` itself |
| `language-topic` | `LanguageTopicPage` | Loads `corpus_language.json` and `week_topics.json` itself |

`useCommunityNotes` receives `enabled = activeView is explore or top-tweets`. The 74 MB note slice is fetched the first time one of those pages opens, then kept. If it fails, `App.tsx` shows a retry panel on those two pages only. The corpus pages show their own loading and error states.

The sidebar's "Dataset Scope" box comes from a `DatasetScope` object that `App.tsx` builds per view: corpus metadata for pages 1, 4 and 5, hook bounds for pages 2 and 3.

## Adding a page

1. Add the id to `ActiveView` and a nav item in `components/layout/Sidebar.tsx`.
2. In `App.tsx`, add a header tab button, a `viewTitle` and `viewSubtitle` branch, a render branch, and a `DatasetScope` if the page uses different data.
3. Put the page in a new `components/<page>/` folder. Put its data logic in `services/`. If it needs a new data file, add it to `local/build_dashboard_data.py`.
