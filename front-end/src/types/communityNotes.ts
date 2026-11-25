export type NoteClassification =
  | 'MISINFORMED_OR_POTENTIALLY_MISLEADING'
  | 'NOT_MISLEADING';

export type ClassificationFilter = 'ALL' | NoteClassification;

export type TimeGranularity = 'day' | 'week' | 'month';

export type SortField =
  | 'noteId'
  | 'tweetId'
  | 'createdAt'
  | 'classification'
  | 'summary';

export type SortDirection = 'asc' | 'desc';

export interface SortConfig {
  field: SortField;
  direction: SortDirection;
}

export interface RawCommunityNote {
  noteId: string;
  tweetId: string;
  authorId: string;
  createdAt: string;
  date: string;
  classification: NoteClassification;
  summary: string;
}

export interface CommunityNote extends RawCommunityNote {
  decodedSummary: string;
  extractedUrls: string[];
  timestampMs: number;
}

export interface NoteFilterState {
  startDate: string;
  endDate: string;
  classification: ClassificationFilter;
  searchQuery: string;
}

export interface OverviewMetrics {
  totalNotes: number;
  potentiallyMisleadingCount: number;
  notMisleadingCount: number;
  uniqueTweetsCount: number;
  potentiallyMisleadingPct: number;
  notMisleadingPct: number;
  notesPerTweetRatio: number;
}

export interface TimeSeriesPoint {
  periodKey: string;
  label: string;
  total: number;
  potentiallyMisleading: number;
  notMisleading: number;
}

export interface ClassificationBreakdownItem {
  classification: NoteClassification;
  label: string;
  shortLabel: string;
  count: number;
  percentage: number;
}

export interface DatasetBounds {
  minDate: string;
  maxDate: string;
  totalRecords: number;
}

export interface DatasetDescriptor {
  id: string;
  title: string;
  subtitle: string;
  sourceUrl: string;
  isLimitedSample: boolean;
  sampleDisclaimer: string;
}

/**
 * Modular data source interface allowing additional local datasets
 * or future analytical/agent adapters to plug in without changing UI views.
 */
export interface NotesDataSource {
  readonly descriptor: DatasetDescriptor;
  loadNotes(): Promise<CommunityNote[]>;
}

/**
 * Reserved contract for future research-assistant integration.
 */
export interface ResearchDatasetContext {
  descriptor: DatasetDescriptor;
  bounds: DatasetBounds;
  activeFilters: NoteFilterState;
  filteredCount: number;
}

export type TopTweetsTimeWindow = 'day' | 'week' | 'all';

export interface TweetNoteSummary {
  rank: number;
  tweetId: string;
  noteCount: number;
  potentiallyMisleadingCount: number;
  notMisleadingCount: number;
  earliestNoteDate: string;
  latestNoteDate: string;
  latestTimestampMs: number;
  notes: CommunityNote[];
}
