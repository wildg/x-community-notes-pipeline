import { RotateCcw, Search, X } from 'lucide-react';
import {
  ClassificationFilter,
  CreatorFilter,
  DatasetBounds,
  NoteFilterState,
} from '../../types/communityNotes';

interface FilterToolbarProps {
  filters: NoteFilterState;
  bounds: DatasetBounds;
  hasActiveFilters: boolean;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onClassificationChange: (value: ClassificationFilter) => void;
  onSearchChange?: (value: string) => void;
  onCreatorTypeChange?: (value: CreatorFilter) => void;
  onReset: () => void;
  showSearch?: boolean;
  rightSlot?: React.ReactNode;
}

export function FilterToolbar({
  filters,
  bounds,
  hasActiveFilters,
  onStartDateChange,
  onEndDateChange,
  onClassificationChange,
  onSearchChange,
  onCreatorTypeChange,
  onReset,
  showSearch = false,
  rightSlot,
}: FilterToolbarProps) {
  return (
    <section
      aria-label="Dataset filters"
      className="rounded-md border border-slate-200 bg-white p-4"
    >
      <div className="flex flex-col lg:flex-row lg:items-end gap-3">
        {showSearch && onSearchChange && (
          <div className="flex-1 min-w-[220px]">
            <label
              htmlFor="notes-search-input"
              className="block text-xs font-semibold text-slate-600 mb-1.5"
            >
              Search Notes
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
              <input
                id="notes-search-input"
                type="text"
                value={filters.searchQuery}
                onChange={(e) => onSearchChange(e.target.value)}
                placeholder="Search note ID, tweet ID, or summary text..."
                className="w-full h-9 rounded-md border border-slate-300 bg-white pl-9 pr-8 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
              />
              {filters.searchQuery && (
                <button
                  type="button"
                  onClick={() => onSearchChange('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  aria-label="Clear search query"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        )}

        <div
          className={`grid grid-cols-1 gap-3 flex-none ${
            onCreatorTypeChange ? 'sm:grid-cols-4' : 'sm:grid-cols-3'
          }`}
        >
          <div>
            <label
              htmlFor="filter-start-date"
              className="block text-xs font-semibold text-slate-600 mb-1.5"
            >
              From Date
            </label>
            <input
              id="filter-start-date"
              type="date"
              value={filters.startDate}
              min={bounds.minDate || undefined}
              max={filters.endDate || bounds.maxDate || undefined}
              onChange={(e) => onStartDateChange(e.target.value)}
              className="w-full h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm font-mono text-slate-900 tabular-nums focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
            />
          </div>

          <div>
            <label
              htmlFor="filter-end-date"
              className="block text-xs font-semibold text-slate-600 mb-1.5"
            >
              To Date
            </label>
            <input
              id="filter-end-date"
              type="date"
              value={filters.endDate}
              min={filters.startDate || bounds.minDate || undefined}
              max={bounds.maxDate || undefined}
              onChange={(e) => onEndDateChange(e.target.value)}
              className="w-full h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm font-mono text-slate-900 tabular-nums focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
            />
          </div>

          <div>
            <label
              htmlFor="filter-classification"
              className="block text-xs font-semibold text-slate-600 mb-1.5"
            >
              Classification
            </label>
            <select
              id="filter-classification"
              value={filters.classification}
              onChange={(e) =>
                onClassificationChange(e.target.value as ClassificationFilter)
              }
              className="w-full h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
            >
              <option value="ALL">All Classifications</option>
              <option value="MISINFORMED_OR_POTENTIALLY_MISLEADING">
                Potentially Misleading
              </option>
              <option value="NOT_MISLEADING">Not Misleading</option>
            </select>
          </div>

          {onCreatorTypeChange && (
            <div>
              <label
                htmlFor="filter-creator-type"
                className="block text-xs font-semibold text-slate-600 mb-1.5"
              >
                Creator Type
              </label>
              <select
                id="filter-creator-type"
                value={filters.creatorType}
                onChange={(e) => onCreatorTypeChange(e.target.value as CreatorFilter)}
                className="w-full h-9 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
              >
                <option value="All">All Creators</option>
                <option value="AI">AI</option>
                <option value="Human">Human</option>
              </select>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 lg:ml-auto shrink-0">
          {hasActiveFilters && (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50 hover:text-navy-900 whitespace-nowrap shrink-0"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Filters
            </button>
          )}
          {rightSlot}
        </div>
      </div>
    </section>
  );
}
