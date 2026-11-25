import { ArrowRight } from 'lucide-react';
import {
  ClassificationBreakdownItem,
  ClassificationFilter,
  DatasetBounds,
  DatasetDescriptor,
  NoteFilterState,
  OverviewMetrics,
  TimeGranularity,
  TimeSeriesPoint,
} from '../../types/communityNotes';
import { FilterToolbar } from '../common/FilterToolbar';
import { SampleDisclosureBanner } from '../common/SampleDisclosureBanner';
import { ClassificationDonutChart } from './ClassificationDonutChart';
import { KpiCards } from './KpiCards';
import { NotesTimeSeriesChart } from './NotesTimeSeriesChart';

interface OverviewPageProps {
  descriptor: DatasetDescriptor;
  bounds: DatasetBounds;
  filters: NoteFilterState;
  hasActiveFilters: boolean;
  isLoading: boolean;
  metrics: OverviewMetrics;
  timeSeries: TimeSeriesPoint[];
  granularity: TimeGranularity;
  classificationBreakdown: ClassificationBreakdownItem[];
  onGranularityChange: (granularity: TimeGranularity) => void;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onClassificationChange: (value: ClassificationFilter) => void;
  onToggleClassification: (value: ClassificationFilter) => void;
  onResetFilters: () => void;
  onNavigateToExplore: () => void;
}

export function OverviewPage({
  descriptor,
  bounds,
  filters,
  hasActiveFilters,
  isLoading,
  metrics,
  timeSeries,
  granularity,
  classificationBreakdown,
  onGranularityChange,
  onStartDateChange,
  onEndDateChange,
  onClassificationChange,
  onToggleClassification,
  onResetFilters,
  onNavigateToExplore,
}: OverviewPageProps) {
  return (
    <div className="space-y-5">
      <SampleDisclosureBanner
        totalRecords={bounds.totalRecords}
        filteredCount={metrics.totalNotes}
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
        onReset={onResetFilters}
        rightSlot={
          <button
            type="button"
            onClick={onNavigateToExplore}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-navy-900 px-3.5 text-xs font-semibold text-white hover:bg-navy-800 whitespace-nowrap shrink-0 transition-colors"
          >
            Inspect {metrics.totalNotes.toLocaleString()} Notes
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        }
      />

      <KpiCards
        metrics={metrics}
        totalSampleCount={bounds.totalRecords}
        isLoading={isLoading}
      />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-stretch">
        <div className="xl:col-span-8 flex flex-col">
          <NotesTimeSeriesChart
            data={timeSeries}
            granularity={granularity}
            onGranularityChange={onGranularityChange}
            activeClassification={filters.classification}
            isLoading={isLoading}
          />
        </div>
        <div className="xl:col-span-4 flex flex-col">
          <ClassificationDonutChart
            breakdown={classificationBreakdown}
            totalNotes={metrics.totalNotes}
            activeClassification={filters.classification}
            onSelectClassification={onToggleClassification}
            isLoading={isLoading}
          />
        </div>
      </div>
    </div>
  );
}
