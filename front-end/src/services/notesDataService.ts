import {
  CommunityNote,
  DatasetBounds,
  DatasetDescriptor,
  NoteFilterState,
  NotesDataSource,
  RawCommunityNote,
  SortConfig,
} from '../types/communityNotes';

/** Every note created in the last N days of the corpus snapshot. Built by local/build_dashboard_data.py. */
export const RECENT_NOTES_DESCRIPTOR: DatasetDescriptor = {
  id: 'community-notes-recent',
  title: 'Recent Community Notes',
  subtitle: 'Every note from the last 30 days of the corpus snapshot',
  sourceUrl: '/data/notes_recent/index.json',
  isLimitedSample: true,
  sampleDisclaimer:
    'These pages show every Community Note created in the last 30 days of the corpus snapshot. Older notes are counted on the Overview, AI vs. Human and Language pages but are not listed here.',
};

export const DATASET_REGISTRY: DatasetDescriptor[] = [RECENT_NOTES_DESCRIPTOR];

const BUILD_HINT = 'Run `.venv/bin/python local/build_dashboard_data.py` from the repo root to build it.';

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

interface ShardIndex {
  columns: string[];
  shards: Array<{ file: string; rows: number }>;
}

interface ShardFile {
  columns: string[];
  rows: unknown[][];
}

async function fetchJson(url: string, what: string): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: 'application/json' } });
  } catch {
    throw new Error(`Could not reach ${what}. ${BUILD_HINT}`);
  }
  // Vite serves index.html for missing files, so a non-JSON body also means "not built".
  const isJson = response.headers.get('content-type')?.includes('json') ?? false;
  if (!response.ok || !isJson) {
    throw new Error(`${what} is missing (HTTP ${response.status}). ${BUILD_HINT}`);
  }
  return response.json();
}

/** Turns a columnar shard ({columns, rows}) into note objects. */
function expandShard(shard: ShardFile, expectedColumns: string[]): RawCommunityNote[] {
  if (shard.columns.join(',') !== expectedColumns.join(',')) {
    throw new Error('A notes shard has different columns from index.json. Rebuild the data.');
  }
  return shard.rows.map((row) => {
    const note: Record<string, unknown> = {};
    shard.columns.forEach((column, i) => {
      note[column] = row[i];
    });
    return note as unknown as RawCommunityNote;
  });
}

export class JsonNotesDataSource implements NotesDataSource {
  readonly descriptor: DatasetDescriptor;

  constructor(descriptor: DatasetDescriptor) {
    this.descriptor = descriptor;
  }

  async loadNotes(): Promise<CommunityNote[]> {
    const index = (await fetchJson(this.descriptor.sourceUrl, `"${this.descriptor.title}" index`)) as ShardIndex;
    if (!Array.isArray(index?.shards) || !Array.isArray(index?.columns)) {
      throw new Error('Invalid notes index: expected "columns" and "shards".');
    }
    const baseUrl = this.descriptor.sourceUrl.slice(0, this.descriptor.sourceUrl.lastIndexOf('/') + 1);
    const shards = await Promise.all(
      index.shards.map(async ({ file, rows }) => {
        const shard = (await fetchJson(`${baseUrl}${file}`, `Notes shard ${file}`)) as ShardFile;
        const notes = expandShard(shard, index.columns);
        if (notes.length !== rows) {
          throw new Error(`Notes shard ${file} has ${notes.length} rows; index.json says ${rows}.`);
        }
        return notes;
      }),
    );
    return shards.flat().map(normalizeRawNote);
  }
}

export function createNotesDataSource(
  descriptor: DatasetDescriptor = RECENT_NOTES_DESCRIPTOR,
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
    if (filters.creatorType !== 'All' && note.creatorType !== filters.creatorType) {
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
      case 'creatorType':
        return a.creatorType.localeCompare(b.creatorType) * factor;
      case 'lang':
        return a.lang.localeCompare(b.lang) * factor;
      case 'currentStatus':
        return (a.currentStatus ?? '').localeCompare(b.currentStatus ?? '') * factor;
      case 'summary':
        return a.decodedSummary.localeCompare(b.decodedSummary) * factor;
      default:
        return 0;
    }
  });

  return copy;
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
    'creatorType',
    'currentStatus',
    'lang',
    'summary',
  ];

  const rows = notes.map((note) =>
    [
      escapeCsvCell(note.noteId),
      escapeCsvCell(note.tweetId),
      escapeCsvCell(note.createdAt),
      escapeCsvCell(note.date),
      escapeCsvCell(note.classification),
      escapeCsvCell(note.creatorType),
      escapeCsvCell(note.currentStatus ?? ''),
      escapeCsvCell(note.lang),
      escapeCsvCell(note.decodedSummary),
    ].join(','),
  );

  return `﻿${[headers.join(','), ...rows].join('\n')}`;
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
