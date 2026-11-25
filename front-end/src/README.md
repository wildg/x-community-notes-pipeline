# `src/`: app source

Start here to find where something lives. The project-level README is [`../README.md`](../README.md).

## Entry points

| File | Role |
| --- | --- |
| `main.tsx` | Mounts `<App />` into `#root` and imports `index.css`. |
| `App.tsx` | The app shell. Holds `activeView` state, renders the `Sidebar`, the sticky header (breadcrumb, title, tab switcher) and the active page. Calls `useCommunityNotes()` once and passes its results down as props. |
| `index.css` | Tailwind v4 import, `@theme` tokens (fonts, `navy-*` colors) and base styles. |

## Folders

| Folder | Holds | README |
| --- | --- | --- |
| `types/` | Shared types for the note-level sample | [types/README.md](types/README.md) |
| `services/` | Data loading, validation, filtering, aggregation and CSV export. Pure functions, no React. | [services/README.md](services/README.md) |
| `hooks/` | `useCommunityNotes`, the state hook for pages 1–3 | [hooks/README.md](hooks/README.md) |
| `components/` | One subfolder per page, plus `layout/` and `common/` | [components/README.md](components/README.md) |

Imports go one way: `types` ← `services` ← `hooks` ← `components` ← `App.tsx`. Services never import React or components.

## How `App.tsx` picks a page

There is no router. `activeView` is a `useState<ActiveView>` (the union is exported from `components/layout/Sidebar.tsx`). A nested ternary maps it to a page:

| `activeView` | Page | Gets props from the hook? |
| --- | --- | --- |
| `overview` | `OverviewPage` | Yes |
| `explore` | `ExploreNotesPage` | Yes |
| `top-tweets` | `TopTweetsPage` | Yes (`notes`, `bounds` only; it filters by its own window) |
| `ai-human` | `AiHumanPage` | No, loads its own aggregate file |
| `language-topic` | `LanguageTopicPage` | No, loads its own aggregate file |

If the note-level sample fails to load, `App.tsx` shows a retry panel on pages 1–3 only. Pages 4–5 show their own loading and error states.

## Adding a page

1. Add the id to `ActiveView` and a nav item in `components/layout/Sidebar.tsx`. Also update the "Dataset Scope" footer in the Sidebar if the page uses its own data.
2. In `App.tsx`, add a header tab button, a `viewTitle` and `viewSubtitle` branch, and a render branch.
3. Put the page in a new `components/<page>/` folder. Put its data logic in `services/`.
