# `src/hooks/`: state for the note-level pages

One hook, `useCommunityNotes.ts`. `App.tsx` calls it once. Its results feed the Sidebar and pages 1–3 (Overview, Explore Notes, Top Tweets). Pages 4–5 do not use it.

## What it does

1. **Loads** the active dataset through `createNotesDataSource(descriptor).loadNotes()` (from `services/notesDataService.ts`). It reloads when `activeDescriptor` changes. The default is `PRIMARY_SAMPLE_DESCRIPTOR`, the 1,000-note sample.
2. **Sets filters to the full range** after each load: `startDate`/`endDate` = the data's min and max date, classification `'ALL'`, empty search.
3. **Derives** everything else with `useMemo`, in this order:

```
notes ─► bounds (computeDatasetBounds)
notes + filters ─► filteredNotes (filterNotes)
   filteredNotes + sortConfig ─► sortedFilteredNotes (sortNotes)
   filteredNotes ─► overviewMetrics, classificationBreakdown
   filteredNotes + granularity ─► timeSeries (computeTimeSeries)
```

All computation lives in the service. The hook only holds state and memoizes.

## State it owns

| State | Default | Changed by |
| --- | --- | --- |
| `activeDescriptor` | `PRIMARY_SAMPLE_DESCRIPTOR` | `setActiveDescriptor` (no UI uses it yet) |
| `notes`, `isLoading`, `error` | `[]`, `true`, `null` | `loadDataset`, `reload` |
| `filters` | full date range, `'ALL'`, `''` | `updateStartDate`, `updateEndDate`, `updateClassification`, `toggleClassification`, `updateSearchQuery`, `resetFilters` |
| `granularity` | `'week'` | `setGranularity` |
| `sortConfig` | `createdAt` descending | `toggleSort` |

## Behaviour worth knowing

- `toggleClassification` sets the filter, or clears it to `'ALL'` if that value is already selected. The Overview donut uses it.
- `toggleSort` flips direction on the same field. A new field starts ascending, except `createdAt`, which starts descending.
- `hasActiveFilters` is true when the dates differ from the data bounds, a classification is chosen, or the search is non-empty. It controls the "Reset Filters" button and the "x / y notes active" banner text.
- Search matches note ID, tweet ID or decoded summary, case-insensitive (`filterNotes`).
- Filters live in memory only. A page reload resets them.
- Top Tweets ignores the shared `filters`. It takes raw `notes` and `bounds` and applies its own date window.

## Returned API

`availableDatasets`, `activeDescriptor`, `setActiveDescriptor`, `reload`, `isLoading`, `error`, `notes`, `bounds`, `filters`, `hasActiveFilters`, `granularity`, `setGranularity`, `sortConfig`, `toggleSort`, `filteredNotes`, `sortedFilteredNotes`, `overviewMetrics`, `classificationBreakdown`, `timeSeries`, and the filter setters above.
