import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  computeDatasetBounds,
  createNotesDataSource,
  DATASET_REGISTRY,
  filterNotes,
  RECENT_NOTES_DESCRIPTOR,
  sortNotes,
} from '../services/notesDataService';
import {
  ClassificationFilter,
  CommunityNote,
  CreatorFilter,
  DatasetBounds,
  DatasetDescriptor,
  NoteFilterState,
  SortConfig,
  SortField,
} from '../types/communityNotes';

/**
 * State for the note-level pages (Explore Notes, Top Tweets).
 * Nothing loads until `enabled` is first true, because the recent-notes slice is large.
 */
export function useCommunityNotes(
  enabled: boolean,
  initialDescriptor: DatasetDescriptor = RECENT_NOTES_DESCRIPTOR,
) {
  const [activeDescriptor, setActiveDescriptor] =
    useState<DatasetDescriptor>(initialDescriptor);
  const [notes, setNotes] = useState<CommunityNote[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [requested, setRequested] = useState<boolean>(enabled);
  const [hasLoaded, setHasLoaded] = useState<boolean>(false);

  const [filters, setFilters] = useState<NoteFilterState>({
    startDate: '',
    endDate: '',
    classification: 'ALL',
    creatorType: 'All',
    searchQuery: '',
  });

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
        creatorType: 'All',
        searchQuery: '',
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Unable to load Community Notes dataset.',
      );
    } finally {
      setIsLoading(false);
      setHasLoaded(true);
    }
  }, []);

  useEffect(() => {
    if (enabled) setRequested(true);
  }, [enabled]);

  useEffect(() => {
    if (requested) void loadDataset(activeDescriptor);
  }, [activeDescriptor, loadDataset, requested]);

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
      filters.creatorType !== 'All' ||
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

  const updateStartDate = useCallback((startDate: string) => {
    setFilters((prev) => ({ ...prev, startDate }));
  }, []);

  const updateEndDate = useCallback((endDate: string) => {
    setFilters((prev) => ({ ...prev, endDate }));
  }, []);

  const updateClassification = useCallback((classification: ClassificationFilter) => {
    setFilters((prev) => ({ ...prev, classification }));
  }, []);

  const updateCreatorType = useCallback((creatorType: CreatorFilter) => {
    setFilters((prev) => ({ ...prev, creatorType }));
  }, []);

  const updateSearchQuery = useCallback((searchQuery: string) => {
    setFilters((prev) => ({ ...prev, searchQuery }));
  }, []);

  const resetFilters = useCallback(() => {
    setFilters({
      startDate: bounds.minDate,
      endDate: bounds.maxDate,
      classification: 'ALL',
      creatorType: 'All',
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
    // Loading until the first load has finished, so pages never flash "no notes".
    isLoading: isLoading || (requested && !hasLoaded),
    error,
    notes,
    bounds,
    filters,
    hasActiveFilters,
    sortConfig,
    toggleSort,
    filteredNotes,
    sortedFilteredNotes,
    updateStartDate,
    updateEndDate,
    updateClassification,
    updateCreatorType,
    updateSearchQuery,
    resetFilters,
  };
}
