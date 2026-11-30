# `src/hooks/`: state for the note-level pages

One hook, `useCommunityNotes.ts`. `App.tsx` calls it once. Its results feed Explore Notes and Top Tweets, and the sidebar's scope box on those pages. The corpus pages (Overview, AI vs. Human, Language & Topics) do not use it.

## What it does

1. **Waits.** `useCommunityNotes(enabled)` loads nothing until `enabled` is first true. `App.tsx` passes true on Explore Notes and Top Tweets. The note slice is about 74 MB, so other pages never pay for it.
2. **Loads** the active dataset through `createNotesDataSource(descriptor).loadNotes()` (from `services/notesDataService.ts`): the shard index, then every shard in parallel. The default is `RECENT_NOTES_DESCRIPTOR`, the last 30 days of the corpus snapshot.
3. **Sets filters to the full range** after each load: `startDate`/`endDate` = the data's min and max date, classification `'ALL'`, creator `'All'`, empty search.
4. **Derives** the rest with `useMemo`:

```
notes ─► bounds (computeDatasetBounds)
notes + filters ─► filteredNotes (filterNotes)
   filteredNotes + sortConfig ─► sortedFilteredNotes (sortNotes)
```

All computation lives in the service. The hook only holds state and memoizes.

## State it owns

| State | Default | Changed by |
| --- | --- | --- |
| `activeDescriptor` | `RECENT_NOTES_DESCRIPTOR` | `setActiveDescriptor` (no UI uses it yet) |
| `notes`, `isLoading`, `error` | `[]`, `false`, `null` | `loadDataset`, `reload` |
| `filters` | full date range, `'ALL'`, `'All'`, `''` | `updateStartDate`, `updateEndDate`, `updateClassification`, `updateCreatorType`, `updateSearchQuery`, `resetFilters` |
| `sortConfig` | `createdAt` descending | `toggleSort` |

## Behaviour worth knowing

- The returned `isLoading` stays true from the first request until the first load finishes, so pages never flash "no notes".
- `toggleSort` flips direction on the same field. A new field starts ascending, except `createdAt`, which starts descending.
- `hasActiveFilters` is true when the dates differ from the data bounds, a classification or creator is chosen, or the search is non-empty. It controls the "Reset Filters" button and the "x / y notes active" banner text.
- Search matches note ID, tweet ID or decoded summary, case-insensitive (`filterNotes`).
- Filters live in memory only. A page reload resets them.
- Top Tweets ignores the shared `filters`. It takes raw `notes` and `bounds` and applies its own date window.

## Returned API

`availableDatasets`, `activeDescriptor`, `setActiveDescriptor`, `reload`, `isLoading`, `error`, `notes`, `bounds`, `filters`, `hasActiveFilters`, `sortConfig`, `toggleSort`, `filteredNotes`, `sortedFilteredNotes`, and the filter setters above.
