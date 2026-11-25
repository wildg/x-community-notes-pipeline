import {
  ClassificationBreakdownItem,
  CommunityNote,
  DatasetBounds,
  DatasetDescriptor,
  NoteClassification,
  NoteFilterState,
  NotesDataSource,
  OverviewMetrics,
  RawCommunityNote,
  SortConfig,
  TimeGranularity,
  TimeSeriesPoint,
} from '../types/communityNotes';

export const PRIMARY_SAMPLE_DESCRIPTOR: DatasetDescriptor = {
  id: 'community-notes-sample-1000',
  title: 'Public Community Notes Sample',
  subtitle: 'Local JSON extract (n = 1,000 notes)',
  sourceUrl: '/assets/aistudio/community_notes_sample_1000_3ac91e43.json',
  isLimitedSample: true,
  sampleDisclaimer:
    'This dashboard analyzes a limited local sample of 1,000 public X Community Notes records (Feb–Nov 2026), not the complete Community Notes dataset.',
};

export const DATASET_REGISTRY: DatasetDescriptor[] = [PRIMARY_SAMPLE_DESCRIPTOR];

const HTML_ENTITY_MAP: Record<string, string> = {
  '&quot;': '"',
  '&amp;': '&',
  '&lt;': '<',
  '&gt;': '>',
  '&commat;': '@',
  '&apos;': "'",
  '&#39;': "'",
  '&#x27;': "'",
  '&nbsp;': ' ',
};

export function decodeHtmlEntities(input: string): string {
  if (!input) return '';
  return input.replace(
    /&(quot|amp|lt|gt|commat|apos|nbsp|#39|#x27);/g,
    (match) => HTML_ENTITY_MAP[match] ?? match,
  );
}

const URL_REGEX = /https?:\/\/[^\s<>"{}|\\^`[\]]+/g;

export function extractUrls(text: string): string[] {
  if (!text) return [];
  const matches = text.match(URL_REGEX);
  if (!matches) return [];
  // Remove trailing punctuation frequently attached to sentences
  const cleaned = matches.map((url) => url.replace(/[.,;:!?)]+$/, ''));
  return Array.from(new Set(cleaned));
}

export function normalizeRawNote(raw: RawCommunityNote): CommunityNote {
  const decodedSummary = decodeHtmlEntities(raw.summary ?? '');
  const timestampMs = Date.parse(raw.createdAt);
  return {
    ...raw,
    decodedSummary,
    extractedUrls: extractUrls(decodedSummary),
    timestampMs: Number.isNaN(timestampMs) ? 0 : timestampMs,
  };
}

export class JsonNotesDataSource implements NotesDataSource {
  readonly descriptor: DatasetDescriptor;

  constructor(descriptor: DatasetDescriptor) {
    this.descriptor = descriptor;
  }

  async loadNotes(): Promise<CommunityNote[]> {
    const response = await fetch(this.descriptor.sourceUrl, {
      headers: { Accept: 'application/json' },
    });

    if (!response.ok) {
      throw new Error(
        `Failed to load dataset "${this.descriptor.title}" (HTTP ${response.status}).`,
      );
    }

    const payload: unknown = await response.json();
    if (!Array.isArray(payload)) {
      throw new Error('Invalid dataset format: expected a JSON array of notes.');
    }

    return (payload as RawCommunityNote[]).map(normalizeRawNote);
  }
}

export function createNotesDataSource(
  descriptor: DatasetDescriptor = PRIMARY_SAMPLE_DESCRIPTOR,
): NotesDataSource {
  return new JsonNotesDataSource(descriptor);
}

export function computeDatasetBounds(notes: CommunityNote[]): DatasetBounds {
  if (notes.length === 0) {
    return { minDate: '', maxDate: '', totalRecords: 0 };
  }

  let minDate = notes[0].date;
  let maxDate = notes[0].date;

  for (let i = 1; i < notes.length; i++) {
    const d = notes[i].date;
    if (d < minDate) minDate = d;
    if (d > maxDate) maxDate = d;
  }

  return {
    minDate,
    maxDate,
    totalRecords: notes.length,
  };
}

export function filterNotes(
  notes: CommunityNote[],
  filters: NoteFilterState,
): CommunityNote[] {
  const query = filters.searchQuery.trim().toLowerCase();

  return notes.filter((note) => {
    if (filters.startDate && note.date < filters.startDate) {
      return false;
    }
    if (filters.endDate && note.date > filters.endDate) {
      return false;
    }
    if (
      filters.classification !== 'ALL' &&
      note.classification !== filters.classification
    ) {
      return false;
    }
    if (query.length > 0) {
      const matchesNoteId = note.noteId.toLowerCase().includes(query);
      const matchesTweetId = note.tweetId.toLowerCase().includes(query);
      const matchesSummary = note.decodedSummary.toLowerCase().includes(query);
      if (!matchesNoteId && !matchesTweetId && !matchesSummary) {
        return false;
      }
    }
    return true;
  });
}

export function sortNotes(
  notes: CommunityNote[],
  sort: SortConfig,
): CommunityNote[] {
  const copy = [...notes];
  const factor = sort.direction === 'asc' ? 1 : -1;

  copy.sort((a, b) => {
    switch (sort.field) {
      case 'createdAt':
        return (a.timestampMs - b.timestampMs) * factor;
      case 'noteId':
        return a.noteId.localeCompare(b.noteId) * factor;
      case 'tweetId':
        return a.tweetId.localeCompare(b.tweetId) * factor;
      case 'classification':
        return a.classification.localeCompare(b.classification) * factor;
      case 'summary':
        return a.decodedSummary.localeCompare(b.decodedSummary) * factor;
      default:
        return 0;
    }
  });

  return copy;
}

export function computeOverviewMetrics(notes: CommunityNote[]): OverviewMetrics {
  const totalNotes = notes.length;
  let potentiallyMisleadingCount = 0;
  let notMisleadingCount = 0;
  const uniqueTweets = new Set<string>();

  for (const note of notes) {
    uniqueTweets.add(note.tweetId);
    if (note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING') {
      potentiallyMisleadingCount += 1;
    } else if (note.classification === 'NOT_MISLEADING') {
      notMisleadingCount += 1;
    }
  }

  const uniqueTweetsCount = uniqueTweets.size;
  const potentiallyMisleadingPct =
    totalNotes > 0 ? (potentiallyMisleadingCount / totalNotes) * 100 : 0;
  const notMisleadingPct =
    totalNotes > 0 ? (notMisleadingCount / totalNotes) * 100 : 0;
  const notesPerTweetRatio =
    uniqueTweetsCount > 0 ? totalNotes / uniqueTweetsCount : 0;

  return {
    totalNotes,
    potentiallyMisleadingCount,
    notMisleadingCount,
    uniqueTweetsCount,
    potentiallyMisleadingPct,
    notMisleadingPct,
    notesPerTweetRatio,
  };
}

export function computeClassificationBreakdown(
  notes: CommunityNote[],
): ClassificationBreakdownItem[] {
  const metrics = computeOverviewMetrics(notes);
  return [
    {
      classification: 'MISINFORMED_OR_POTENTIALLY_MISLEADING',
      label: 'Potentially Misleading',
      shortLabel: 'Misleading',
      count: metrics.potentiallyMisleadingCount,
      percentage: metrics.potentiallyMisleadingPct,
    },
    {
      classification: 'NOT_MISLEADING',
      label: 'Not Misleading',
      shortLabel: 'Not Misleading',
      count: metrics.notMisleadingCount,
      percentage: metrics.notMisleadingPct,
    },
  ];
}

function getIsoWeekStart(dateStr: string): string {
  const [year, month, day] = dateStr.split('-').map(Number);
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  const dayOfWeek = utcDate.getUTCDay(); // 0 = Sun, 1 = Mon...
  const diffToMonday = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
  utcDate.setUTCDate(utcDate.getUTCDate() + diffToMonday);
  return utcDate.toISOString().slice(0, 10);
}

const MONTH_NAMES = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

function formatPeriodLabel(periodKey: string, granularity: TimeGranularity): string {
  if (granularity === 'month') {
    const [year, month] = periodKey.split('-').map(Number);
    return `${MONTH_NAMES[(month - 1) % 12]} ${year}`;
  }
  const [year, month, day] = periodKey.split('-').map(Number);
  const label = `${MONTH_NAMES[(month - 1) % 12]} ${day}`;
  return granularity === 'week' ? `Wk ${label}` : `${label}, ${year.toString().slice(2)}`;
}

export function computeTimeSeries(
  notes: CommunityNote[],
  granularity: TimeGranularity,
): TimeSeriesPoint[] {
  if (notes.length === 0) return [];

  const buckets = new Map<
    string,
    { total: number; potentiallyMisleading: number; notMisleading: number }
  >();

  for (const note of notes) {
    let key: string;
    if (granularity === 'month') {
      key = note.date.slice(0, 7);
    } else if (granularity === 'week') {
      key = getIsoWeekStart(note.date);
    } else {
      key = note.date;
    }

    let bucket = buckets.get(key);
    if (!bucket) {
      bucket = { total: 0, potentiallyMisleading: 0, notMisleading: 0 };
      buckets.set(key, bucket);
    }
    bucket.total += 1;
    if (note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING') {
      bucket.potentiallyMisleading += 1;
    } else if (note.classification === 'NOT_MISLEADING') {
      bucket.notMisleading += 1;
    }
  }

  return Array.from(buckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([periodKey, counts]) => ({
      periodKey,
      label: formatPeriodLabel(periodKey, granularity),
      total: counts.total,
      potentiallyMisleading: counts.potentiallyMisleading,
      notMisleading: counts.notMisleading,
    }));
}

export function formatClassificationLabel(
  classification: NoteClassification,
): string {
  return classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING'
    ? 'Potentially Misleading'
    : 'Not Misleading';
}

export function formatUtcTimestamp(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  const yyyy = date.getUTCFullYear();
  const mm = String(date.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(date.getUTCDate()).padStart(2, '0');
  const hh = String(date.getUTCHours()).padStart(2, '0');
  const min = String(date.getUTCMinutes()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd} ${hh}:${min} UTC`;
}

function escapeCsvCell(value: string): string {
  const normalized = value.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  if (/[",\n]/.test(normalized)) {
    return `"${normalized.replace(/"/g, '""')}"`;
  }
  return normalized;
}

export function buildNotesCsv(notes: CommunityNote[]): string {
  const headers = [
    'noteId',
    'tweetId',
    'createdAt',
    'date',
    'classification',
    'summary',
  ];

  const rows = notes.map((note) =>
    [
      escapeCsvCell(note.noteId),
      escapeCsvCell(note.tweetId),
      escapeCsvCell(note.createdAt),
      escapeCsvCell(note.date),
      escapeCsvCell(note.classification),
      escapeCsvCell(note.decodedSummary),
    ].join(','),
  );

  return `\uFEFF${[headers.join(','), ...rows].join('\n')}`;
}

export function triggerCsvDownload(notes: CommunityNote[], filenamePrefix = 'community_notes_filtered'): void {
  const csvContent = buildNotesCsv(notes);
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  const dateStamp = new Date().toISOString().slice(0, 10);
  link.href = url;
  link.download = `${filenamePrefix}_${dateStamp}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
