import { useEffect, useMemo, useState } from 'react';
import { ArrowRight, RefreshCw } from 'lucide-react';
import {
  computeClassificationBreakdown,
  computeCorpusMetrics,
  computeTimeSeries,
  CorpusAggregate,
  filterAggregateRows,
  loadCorpusOverview,
  OverviewRow,
} from '../../services/corpusAggregateService';
import {
  ClassificationFilter,
  DatasetBounds,
  NoteFilterState,
  TimeGranularity,
} from '../../types/communityNotes';
import { FilterToolbar } from '../common/FilterToolbar';
import { SampleDisclosureBanner } from '../common/SampleDisclosureBanner';
import { ClassificationDonutChart } from './ClassificationDonutChart';
import { KpiCards } from './KpiCards';
import { NotesTimeSeriesChart } from './NotesTimeSeriesChart';

interface OverviewPageProps {
  onNavigateToExplore: () => void;
}

/** Overview of the full corpus. Loads corpus_overview.json itself (shared, fetched once). */
export function OverviewPage({ onNavigateToExplore }: OverviewPageProps) {
  const [data, setData] = useState<CorpusAggregate<OverviewRow> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [granularity, setGranularity] = useState<TimeGranularity>('month');
  const [filters, setFilters] = useState<NoteFilterState>({
    startDate: '',
    endDate: '',
    classification: 'ALL',
    creatorType: 'All',
    searchQuery: '',
  });

  useEffect(() => {
    let alive = true;
    setError(null);
    loadCorpusOverview()
      .then((loaded) => {
        if (!alive) return;
        setData(loaded);
        setFilters((prev) => ({
          ...prev,
          startDate: prev.startDate || loaded.meta.period_start,
          endDate: prev.endDate || loaded.meta.period_end,
        }));
      })
      .catch((err: unknown) => {
        if (alive) setError(err instanceof Error ? err.message : 'Unable to load the corpus summary.');
      });
    return () => {
      alive = false;
    };
  }, [attempt]);

  const bounds: DatasetBounds = data
    ? { minDate: data.meta.period_start, maxDate: data.meta.period_end, totalRecords: data.meta.total_notes }
    : { minDate: '', maxDate: '', totalRecords: 0 };

  const rows = useMemo(
    () =>
      data
        ? filterAggregateRows(data.rows, {
            from: filters.startDate,
            to: filters.endDate,
            creatorType: filters.creatorType,
            classification: filters.classification === 'ALL' ? 'All' : filters.classification,
          })
        : [],
    [data, filters],
  );
  const metrics = useMemo(() => computeCorpusMetrics(rows), [rows]);
  const breakdown = useMemo(() => computeClassificationBreakdown(metrics), [metrics]);
  const timeSeries = useMemo(() => computeTimeSeries(rows, granularity), [rows, granularity]);

  const hasActiveFilters =
    !!data &&
    (filters.startDate !== bounds.minDate ||
      filters.endDate !== bounds.maxDate ||
      filters.classification !== 'ALL' ||
      filters.creatorType !== 'All');

  const resetFilters = () =>
    setFilters({
      startDate: bounds.minDate,
      endDate: bounds.maxDate,
      classification: 'ALL',
      creatorType: 'All',
      searchQuery: '',
    });

  const setClassification = (classification: ClassificationFilter) =>
    setFilters((prev) => ({ ...prev, classification }));
  const toggleClassification = (classification: ClassificationFilter) =>
    setFilters((prev) => ({
      ...prev,
      classification: prev.classification === classification ? 'ALL' : classification,
    }));

  if (error) {
    return (
      <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-center max-w-lg mx-auto my-12">
        <h2 className="text-base font-semibold text-slate-900">Unable to load the corpus summary</h2>
        <p className="mt-1.5 text-xs text-slate-600">{error}</p>
        <button
          type="button"
          onClick={() => setAttempt((n) => n + 1)}
          className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-navy-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry Loading Data
        </button>
      </div>
    );
  }

  const isLoading = !data;

  return (
    <div className="space-y-5">
      <SampleDisclosureBanner
        heading="Full corpus"
        loadedLabel="notes in the corpus"
        totalRecords={bounds.totalRecords}
        filteredCount={metrics.totalNotes}
        isFiltered={hasActiveFilters}
        disclaimer={
          data
            ? `Every Community Note in the ${data.meta.snapshot_date} snapshot (${data.meta.period_start} to ${data.meta.period_end}). Status and AI/Human type are as of the snapshot date. Deleted notes are not included.`
            : 'Loading the full corpus summary…'
        }
      />

      <FilterToolbar
        filters={filters}
        bounds={bounds}
        hasActiveFilters={hasActiveFilters}
        onStartDateChange={(startDate) => setFilters((prev) => ({ ...prev, startDate }))}
        onEndDateChange={(endDate) => setFilters((prev) => ({ ...prev, endDate }))}
        onClassificationChange={setClassification}
        onCreatorTypeChange={(creatorType) => setFilters((prev) => ({ ...prev, creatorType }))}
        onReset={resetFilters}
        rightSlot={
          <button
            type="button"
            onClick={onNavigateToExplore}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-navy-900 px-3.5 text-xs font-semibold text-white hover:bg-navy-800 whitespace-nowrap shrink-0 transition-colors"
          >
            Browse Recent Notes
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      />

      <KpiCards
        metrics={metrics}
        totalCorpusCount={bounds.totalRecords}
        isLoading={isLoading}
      />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-stretch">
        <div className="xl:col-span-8 flex flex-col">
          <NotesTimeSeriesChart
            data={timeSeries}
            granularity={granularity}
            onGranularityChange={setGranularity}
            activeClassification={filters.classification}
            isLoading={isLoading}
          />
        </div>
        <div className="xl:col-span-4 flex flex-col">
          <ClassificationDonutChart
            breakdown={breakdown}
            totalNotes={metrics.totalNotes}
            activeClassification={filters.classification}
            onSelectClassification={toggleClassification}
            isLoading={isLoading}
          />
        </div>
      </div>
    </div>
  );
}
