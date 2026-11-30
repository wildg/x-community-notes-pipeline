import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
} from 'lucide-react';
import { triggerCsvDownload } from '../../services/notesDataService';
import {
  formatClassificationLabel,
  formatStatusLabel,
  languageName,
} from '../../services/labels';
import {
  ClassificationFilter,
  CommunityNote,
  CreatorFilter,
  DatasetBounds,
  DatasetDescriptor,
  NoteFilterState,
  SortConfig,
  SortField,
} from '../../types/communityNotes';
import { FilterToolbar } from '../common/FilterToolbar';
import { SampleDisclosureBanner } from '../common/SampleDisclosureBanner';
import { NoteDetailDrawer } from './NoteDetailDrawer';

interface ExploreNotesPageProps {
  descriptor: DatasetDescriptor;
  bounds: DatasetBounds;
  filters: NoteFilterState;
  hasActiveFilters: boolean;
  isLoading: boolean;
  notes: CommunityNote[];
  sortConfig: SortConfig;
  onToggleSort: (field: SortField) => void;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onClassificationChange: (value: ClassificationFilter) => void;
  onCreatorTypeChange: (value: CreatorFilter) => void;
  onSearchChange: (value: string) => void;
  onResetFilters: () => void;
}

export function ExploreNotesPage({
  descriptor,
  bounds,
  filters,
  hasActiveFilters,
  isLoading,
  notes,
  sortConfig,
  onToggleSort,
  onStartDateChange,
  onEndDateChange,
  onClassificationChange,
  onCreatorTypeChange,
  onSearchChange,
  onResetFilters,
}: ExploreNotesPageProps) {
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(25);
  const [selectedNote, setSelectedNote] = useState<CommunityNote | null>(null);

  // Reset pagination whenever filtered/sorted rows or page size change
  useEffect(() => {
    setPage(1);
  }, [notes.length, pageSize, sortConfig.field, sortConfig.direction]);

  const totalPages = Math.max(1, Math.ceil(notes.length / pageSize));
  const safePage = Math.min(page, totalPages);

  const paginatedNotes = useMemo(() => {
    const startIdx = (safePage - 1) * pageSize;
    return notes.slice(startIdx, startIdx + pageSize);
  }, [notes, pageSize, safePage]);

  const startRow = notes.length === 0 ? 0 : (safePage - 1) * pageSize + 1;
  const endRow = Math.min(notes.length, safePage * pageSize);

  const renderSortIcon = (field: SortField) => {
    if (sortConfig.field !== field) {
      return <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" />;
    }
    return sortConfig.direction === 'asc' ? (
      <ArrowUp className="h-3.5 w-3.5 text-navy-900" />
    ) : (
      <ArrowDown className="h-3.5 w-3.5 text-navy-900" />
    );
  };

  const columns: Array<{
    field: SortField;
    label: string;
    widthClass: string;
  }> = [
    { field: 'noteId', label: 'Note ID', widthClass: 'w-[175px]' },
    { field: 'tweetId', label: 'Tweet ID', widthClass: 'w-[175px]' },
    { field: 'createdAt', label: 'Creation Date', widthClass: 'w-[130px]' },
    { field: 'classification', label: 'Classification', widthClass: 'w-[190px]' },
    { field: 'creatorType', label: 'Creator', widthClass: 'w-[90px]' },
    { field: 'lang', label: 'Lang', widthClass: 'w-[70px]' },
    { field: 'currentStatus', label: 'Status', widthClass: 'w-[150px]' },
    { field: 'summary', label: 'Note Summary', widthClass: 'min-w-[300px]' },
  ];

  return (
    <div className="space-y-5">
      <SampleDisclosureBanner
        heading="Recent notes"
        loadedLabel="notes loaded"
        totalRecords={bounds.totalRecords}
        filteredCount={notes.length}
        isFiltered={hasActiveFilters}
        disclaimer={descriptor.sampleDisclaimer}
      />

      <FilterToolbar
        filters={filters}
        bounds={bounds}
        hasActiveFilters={hasActiveFilters}
        onStartDateChange={onStartDateChange}
        onEndDateChange={onEndDateChange}
        onClassificationChange={onClassificationChange}
        onCreatorTypeChange={onCreatorTypeChange}
        onSearchChange={onSearchChange}
        onReset={onResetFilters}
        showSearch
        rightSlot={
          <button
            type="button"
            disabled={isLoading || notes.length === 0}
            onClick={() => triggerCsvDownload(notes)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-navy-900 px-3.5 text-xs font-semibold text-white hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-45 whitespace-nowrap shrink-0 transition-colors"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV ({notes.length.toLocaleString()})
          </button>
        }
      />

      {/* Data Grid Card */}
      <section
        aria-label="Community Notes records table"
        className="rounded-md border border-slate-200 bg-white overflow-hidden"
      >
        {/* Table Meta Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-200 px-4 py-3 bg-slate-50/70 text-xs text-slate-600">
          <div className="tabular-nums">
            {isLoading ? (
              <span>Loading recent notes (about 70 MB on the first visit)...</span>
            ) : notes.length === 0 ? (
              <span>No notes match the current filter criteria.</span>
            ) : (
              <span>
                Showing{' '}
                <span className="font-mono font-semibold text-navy-900">
                  {startRow.toLocaleString()}–{endRow.toLocaleString()}
                </span>{' '}
                of{' '}
                <span className="font-mono font-semibold text-navy-900">
                  {notes.length.toLocaleString()}
                </span>{' '}
                matching notes
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="page-size-select" className="text-slate-500">
              Rows per page
            </label>
            <select
              id="page-size-select"
              value={pageSize}
              onChange={(e) => setPageSize(Number(e.target.value))}
              className="h-7 rounded border border-slate-300 bg-white px-2 text-xs font-mono text-slate-800 focus:border-navy-700 focus:outline-none"
            >
              <option value={25}>25</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
            </select>
          </div>
        </div>

        {/* Table Content */}
        {isLoading ? (
          <div className="divide-y divide-slate-100">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div
                key={idx}
                className="grid grid-cols-12 gap-4 px-4 py-3.5 animate-pulse"
              >
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-4 h-4 bg-slate-100 rounded" />
              </div>
            ))}
          </div>
        ) : notes.length === 0 ? (
          <div className="py-16 px-4 text-center">
            <p className="text-sm font-semibold text-slate-800">
              No matching Community Notes found
            </p>
            <p className="mt-1 text-xs text-slate-500 max-w-md mx-auto">
              Try broadening your date range, clearing the search query, or switching
              to All Classifications.
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={onResetFilters}
                className="mt-4 inline-flex h-9 items-center rounded-md border border-slate-300 bg-white px-3.5 text-xs font-semibold text-navy-900 hover:bg-slate-50"
              >
                Clear All Filters
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-600">
                  {columns.map((col) => {
                    const isSorted = sortConfig.field === col.field;
                    return (
                      <th
                        key={col.field}
                        scope="col"
                        className={`px-4 py-3 ${col.widthClass}`}
                      >
                        <button
                          type="button"
                          onClick={() => onToggleSort(col.field)}
                          className={`inline-flex items-center gap-1.5 hover:text-navy-900 transition-colors ${
                            isSorted ? 'text-navy-900 font-bold' : ''
                          }`}
                        >
                          <span>{col.label}</span>
                          {renderSortIcon(col.field)}
                        </button>
                      </th>
                    );
                  })}
                  <th scope="col" className="w-[64px] px-3 py-3 text-right">
                    <span className="sr-only">Inspect</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {paginatedNotes.map((note) => {
                  const isMisleading =
                    note.classification ===
                    'MISINFORMED_OR_POTENTIALLY_MISLEADING';
                  return (
                    <tr
                      key={note.noteId}
                      onClick={() => setSelectedNote(note)}
                      className="group cursor-pointer hover:bg-navy-50/50 transition-colors"
                    >
                      <td className="px-4 py-3 font-mono text-[12px] text-slate-900 align-top whitespace-nowrap">
                        {note.noteId}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-slate-700 align-top whitespace-nowrap">
                        {note.tweetId}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-slate-700 align-top whitespace-nowrap tabular-nums">
                        {note.date}
                      </td>
                      <td className="px-4 py-3 align-top whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1.5 font-medium ${
                            isMisleading ? 'text-amber-800' : 'text-sky-800'
                          }`}
                        >
                          {isMisleading ? (
                            <AlertTriangle className="h-3.5 w-3.5 text-amber-700 shrink-0" />
                          ) : (
                            <CheckCircle2 className="h-3.5 w-3.5 text-sky-700 shrink-0" />
                          )}
                          <span>
                            {formatClassificationLabel(note.classification)}
                          </span>
                        </span>
                      </td>
                      <td className="px-4 py-3 align-top whitespace-nowrap">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${
                            note.creatorType === 'AI' ? 'bg-teal-50 text-teal-800' : 'bg-blue-50 text-blue-800'
                          }`}
                        >
                          {note.creatorType}
                        </span>
                      </td>
                      <td
                        className="px-4 py-3 font-mono text-[12px] text-slate-700 align-top whitespace-nowrap"
                        title={languageName(note.lang)}
                      >
                        {note.lang}
                      </td>
                      <td className="px-4 py-3 text-[12px] text-slate-700 align-top whitespace-nowrap">
                        {formatStatusLabel(note.currentStatus)}
                      </td>
                      <td className="px-4 py-3 text-[13px] text-slate-700 align-top leading-relaxed">
                        <p className="line-clamp-2">{note.decodedSummary}</p>
                      </td>
                      <td className="px-3 py-3 align-top text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedNote(note);
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 group-hover:border-navy-700/30 group-hover:text-navy-900"
                          aria-label={`Inspect note ${note.noteId}`}
                        >
                          <Eye className="h-3 w-3" />
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination Footer */}
        {!isLoading && notes.length > 0 && (
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-t border-slate-200 px-4 py-3 bg-slate-50/50 text-xs">
            <span className="text-slate-500 tabular-nums">
              Page{' '}
              <span className="font-mono font-semibold text-navy-900">
                {safePage}
              </span>{' '}
              of{' '}
              <span className="font-mono font-semibold text-navy-900">
                {totalPages}
              </span>
            </span>

            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Previous
              </button>
              <button
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </section>

      <NoteDetailDrawer
        note={selectedNote}
        onClose={() => setSelectedNote(null)}
      />
    </div>
  );
}
