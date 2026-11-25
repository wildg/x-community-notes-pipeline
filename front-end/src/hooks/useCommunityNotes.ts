import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  computeClassificationBreakdown,
  computeDatasetBounds,
  computeOverviewMetrics,
  computeTimeSeries,
  createNotesDataSource,
  DATASET_REGISTRY,
  filterNotes,
  PRIMARY_SAMPLE_DESCRIPTOR,
  sortNotes,
} from '../services/notesDataService';
import {
  ClassificationFilter,
  CommunityNote,
  DatasetBounds,
  DatasetDescriptor,
  NoteFilterState,
  SortConfig,
  SortField,
  TimeGranularity,
} from '../types/communityNotes';

export function useCommunityNotes(
  initialDescriptor: DatasetDescriptor = PRIMARY_SAMPLE_DESCRIPTOR,
) {
  const [activeDescriptor, setActiveDescriptor] =
    useState<DatasetDescriptor>(initialDescriptor);
  const [notes, setNotes] = useState<CommunityNote[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [filters, setFilters] = useState<NoteFilterState>({
    startDate: '',
    endDate: '',
    classification: 'ALL',
    searchQuery: '',
  });

  const [granularity, setGranularity] = useState<TimeGranularity>('week');
  const [sortConfig, setSortConfig] = useState<SortConfig>({
    field: 'createdAt',
    direction: 'desc',
  });

  const loadDataset = useCallback(async (descriptor: DatasetDescriptor) => {
    setIsLoading(true);
    setError(null);
    try {
      const source = createNotesDataSource(descriptor);
      const loaded = await source.loadNotes();
      const loadedBounds = computeDatasetBounds(loaded);
      setNotes(loaded);
      setFilters({
        startDate: loadedBounds.minDate,
        endDate: loadedBounds.maxDate,
        classification: 'ALL',
        searchQuery: '',
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to load Community Notes dataset.',
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDataset(activeDescriptor);
  }, [activeDescriptor, loadDataset]);

  const bounds: DatasetBounds = useMemo(
    () => computeDatasetBounds(notes),
    [notes],
  );

  const hasActiveFilters = useMemo(() => {
    if (!bounds.minDate && !bounds.maxDate) return false;
    return (
      (filters.startDate !== '' && filters.startDate !== bounds.minDate) ||
      (filters.endDate !== '' && filters.endDate !== bounds.maxDate) ||
      filters.classification !== 'ALL' ||
      filters.searchQuery.trim() !== ''
    );
  }, [bounds.maxDate, bounds.minDate, filters]);

  const filteredNotes = useMemo(
    () => filterNotes(notes, filters),
    [notes, filters],
  );

  const sortedFilteredNotes = useMemo(
    () => sortNotes(filteredNotes, sortConfig),
    [filteredNotes, sortConfig],
  );

  const overviewMetrics = useMemo(
    () => computeOverviewMetrics(filteredNotes),
    [filteredNotes],
  );

  const classificationBreakdown = useMemo(
    () => computeClassificationBreakdown(filteredNotes),
    [filteredNotes],
  );

  const timeSeries = useMemo(
    () => computeTimeSeries(filteredNotes, granularity),
    [filteredNotes, granularity],
  );

  const updateStartDate = useCallback((startDate: string) => {
    setFilters((prev) => ({ ...prev, startDate }));
  }, []);

  const updateEndDate = useCallback((endDate: string) => {
    setFilters((prev) => ({ ...prev, endDate }));
  }, []);

  const updateClassification = useCallback((classification: ClassificationFilter) => {
    setFilters((prev) => ({ ...prev, classification }));
  }, []);

  const toggleClassification = useCallback((classification: ClassificationFilter) => {
    setFilters((prev) => ({
      ...prev,
      classification: prev.classification === classification ? 'ALL' : classification,
    }));
  }, []);

  const updateSearchQuery = useCallback((searchQuery: string) => {
    setFilters((prev) => ({ ...prev, searchQuery }));
  }, []);

  const resetFilters = useCallback(() => {
    setFilters({
      startDate: bounds.minDate,
      endDate: bounds.maxDate,
      classification: 'ALL',
      searchQuery: '',
    });
  }, [bounds.maxDate, bounds.minDate]);

  const toggleSort = useCallback((field: SortField) => {
    setSortConfig((prev) => {
      if (prev.field === field) {
        return {
          field,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      return {
        field,
        direction: field === 'createdAt' ? 'desc' : 'asc',
      };
    });
  }, []);

  return {
    availableDatasets: DATASET_REGISTRY,
    activeDescriptor,
    setActiveDescriptor,
    reload: () => loadDataset(activeDescriptor),
    isLoading,
    error,
    notes,
    bounds,
    filters,
    hasActiveFilters,
    granularity,
    setGranularity,
    sortConfig,
    toggleSort,
    filteredNotes,
    sortedFilteredNotes,
    overviewMetrics,
    classificationBreakdown,
    timeSeries,
    updateStartDate,
    updateEndDate,
    updateClassification,
    toggleClassification,
    updateSearchQuery,
    resetFilters,
  };
}
