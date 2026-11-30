/**
 * Full-corpus aggregate counts (every note in the corpus snapshot).
 * Built by local/build_dashboard_data.py from exports/corpus_<date>/.
 * Every row is a count, not an individual note.
 */
import {
  ClassificationBreakdownItem,
  CREATOR_TYPES,
  CreatorFilter,
  CreatorType,
  NoteClassification,
  TimeGranularity,
  TimeSeriesPoint,
} from '../types/communityNotes';
import { formatPeriodLabel, periodKeyFor } from './dateBuckets';

export const CORPUS_OVERVIEW_URL = '/data/corpus_overview.json';
export const CORPUS_LANGUAGE_URL = '/data/corpus_language.json';

export const MISLEADING: NoteClassification = 'MISINFORMED_OR_POTENTIALLY_MISLEADING';
export const NOT_MISLEADING: NoteClassification = 'NOT_MISLEADING';
/** Status values in the overview file, in display order. NO_STATUS = missing from status history. */
export const STATUSES = [
  'CURRENTLY_RATED_HELPFUL',
  'CURRENTLY_RATED_NOT_HELPFUL',
  'NEEDS_MORE_RATINGS',
  'NO_STATUS',
] as const;

export interface CorpusMeta {
  source: string;
  snapshot_date: string;
  generated_at: string;
  period_start: string;
  period_end: string;
  first_ai_date: string;
  total_notes: number;
  caveats: string[];
}

export interface OverviewRow {
  date: string;
  creatorType: CreatorType;
  /** MISINFORMED_OR_POTENTIALLY_MISLEADING, NOT_MISLEADING, or UNKNOWN. */
  classification: string;
  status: string;
  count: number;
}

export interface LanguageRow {
  date: string;
  creatorType: CreatorType;
  lang: string;
  count: number;
}

export interface CorpusAggregate<Row> {
  meta: CorpusMeta;
  rows: Row[];
}

export interface AggregateFilters {
  from: string;
  to: string;
  creatorType: CreatorFilter;
  classification?: 'All' | NoteClassification;
  lang?: string;
}

const OVERVIEW_COLUMNS = ['date', 'creatorType', 'classification', 'status', 'count'];
const LANGUAGE_COLUMNS = ['date', 'creatorType', 'lang', 'count'];
const BUILD_HINT = 'Run `.venv/bin/python local/build_dashboard_data.py` from the repo root.';

function isMeta(value: unknown): value is CorpusMeta {
  if (!value || typeof value !== 'object') return false;
  const m = value as Partial<CorpusMeta>;
  return (
    Number.isSafeInteger(m.total_notes) && (m.total_notes ?? -1) >= 0 &&
    typeof m.period_start === 'string' && typeof m.period_end === 'string' &&
    m.period_start <= m.period_end &&
    typeof m.snapshot_date === 'string' && typeof m.first_ai_date === 'string' &&
    Array.isArray(m.caveats)
  );
}

/**
 * Expands a columnar file and checks it: columns match, dates inside the period,
 * creator is AI or Human, counts are positive integers, no duplicate keys,
 * and the counts sum to meta.total_notes.
 */
export function expandAggregate<Row>(payload: unknown, columns: string[]): CorpusAggregate<Row> {
  const p = payload as { meta?: unknown; columns?: unknown; rows?: unknown };
  if (!p || !isMeta(p.meta) || !Array.isArray(p.columns) || !Array.isArray(p.rows)) {
    throw new Error('Corpus file is missing meta, columns or rows.');
  }
  if (p.columns.join(',') !== columns.join(',')) {
    throw new Error(`Corpus file columns are ${p.columns.join(',')}; expected ${columns.join(',')}.`);
  }
  const meta = p.meta;
  const seen = new Set<string>();
  let total = 0;
  const rows = (p.rows as unknown[]).map((raw) => {
    if (!Array.isArray(raw) || raw.length !== columns.length) {
      throw new Error(`Corpus file has an invalid row: ${JSON.stringify(raw)}`);
    }
    const count = raw[raw.length - 1];
    const date = raw[0];
    if (
      typeof date !== 'string' || date < meta.period_start || date > meta.period_end ||
      !CREATOR_TYPES.includes(raw[1] as CreatorType) ||
      !Number.isSafeInteger(count) || (count as number) <= 0
    ) {
      throw new Error(`Corpus file has an invalid row: ${JSON.stringify(raw)}`);
    }
    const key = JSON.stringify(raw.slice(0, -1));
    if (seen.has(key)) throw new Error(`Corpus file has a duplicate row: ${key}`);
    seen.add(key);
    total += count as number;
    const row: Record<string, unknown> = {};
    columns.forEach((column, i) => {
      row[column] = raw[i];
    });
    return row as Row;
  });
  if (total !== meta.total_notes) {
    throw new Error(`Corpus rows sum to ${total}; meta.total_notes says ${meta.total_notes}.`);
  }
  return { meta, rows };
}

async function fetchAggregate<Row>(url: string, columns: string[]): Promise<CorpusAggregate<Row>> {
  const response = await fetch(url, { headers: { Accept: 'application/json' } });
  const isJson = response.headers.get('content-type')?.includes('json') ?? false;
  if (!response.ok || !isJson) {
    throw new Error(`${url} could not be loaded (HTTP ${response.status}). ${BUILD_HINT}`);
  }
  return expandAggregate<Row>(await response.json(), columns);
}

// Each file is fetched once per page load and shared by every page.
let overviewPromise: Promise<CorpusAggregate<OverviewRow>> | null = null;
let languagePromise: Promise<CorpusAggregate<LanguageRow>> | null = null;

export function loadCorpusOverview(): Promise<CorpusAggregate<OverviewRow>> {
  overviewPromise ??= fetchAggregate<OverviewRow>(CORPUS_OVERVIEW_URL, OVERVIEW_COLUMNS).catch((err) => {
    overviewPromise = null; // allow a retry
    throw err;
  });
  return overviewPromise;
}

export function loadCorpusLanguage(): Promise<CorpusAggregate<LanguageRow>> {
  languagePromise ??= fetchAggregate<LanguageRow>(CORPUS_LANGUAGE_URL, LANGUAGE_COLUMNS).catch((err) => {
    languagePromise = null;
    throw err;
  });
  return languagePromise;
}

export function filterAggregateRows<Row extends { date: string; creatorType: CreatorType }>(
  rows: Row[],
  filters: AggregateFilters,
): Row[] {
  if (!filters.from || !filters.to || filters.from > filters.to) return [];
  return rows.filter((row) => {
    if (row.date < filters.from || row.date > filters.to) return false;
    if (filters.creatorType !== 'All' && row.creatorType !== filters.creatorType) return false;
    const r = row as unknown as Partial<OverviewRow & LanguageRow>;
    if (filters.classification && filters.classification !== 'All' && r.classification !== filters.classification) {
      return false;
    }
    if (filters.lang && filters.lang !== 'All' && r.lang !== filters.lang) return false;
    return true;
  });
}

/** Sums counts by one field. */
export function sumBy<Row extends { count: number }>(rows: Row[], field: keyof Row): Record<string, number> {
  const result: Record<string, number> = {};
  for (const row of rows) {
    const key = String(row[field]);
    result[key] = (result[key] ?? 0) + row.count;
  }
  return result;
}

export function totalCount(rows: Array<{ count: number }>): number {
  return rows.reduce((acc, row) => acc + row.count, 0);
}

export interface CorpusMetrics {
  totalNotes: number;
  aiCount: number;
  humanCount: number;
  aiPct: number;
  potentiallyMisleadingCount: number;
  notMisleadingCount: number;
  potentiallyMisleadingPct: number;
  notMisleadingPct: number;
  helpfulCount: number;
  helpfulPct: number;
  needsMoreRatingsCount: number;
  needsMoreRatingsPct: number;
}

const pctOf = (part: number, whole: number) => (whole > 0 ? (part / whole) * 100 : 0);

export function computeCorpusMetrics(rows: OverviewRow[]): CorpusMetrics {
  const total = totalCount(rows);
  const byCreator = sumBy(rows, 'creatorType');
  const byClass = sumBy(rows, 'classification');
  const byStatus = sumBy(rows, 'status');
  const aiCount = byCreator.AI ?? 0;
  const misleading = byClass[MISLEADING] ?? 0;
  const notMisleading = byClass[NOT_MISLEADING] ?? 0;
  const helpful = byStatus.CURRENTLY_RATED_HELPFUL ?? 0;
  const nmr = byStatus.NEEDS_MORE_RATINGS ?? 0;
  return {
    totalNotes: total,
    aiCount,
    humanCount: byCreator.Human ?? 0,
    aiPct: pctOf(aiCount, total),
    potentiallyMisleadingCount: misleading,
    notMisleadingCount: notMisleading,
    potentiallyMisleadingPct: pctOf(misleading, total),
    notMisleadingPct: pctOf(notMisleading, total),
    helpfulCount: helpful,
    helpfulPct: pctOf(helpful, total),
    needsMoreRatingsCount: nmr,
    needsMoreRatingsPct: pctOf(nmr, total),
  };
}

export function computeClassificationBreakdown(metrics: CorpusMetrics): ClassificationBreakdownItem[] {
  return [
    {
      classification: MISLEADING,
      label: 'Potentially Misleading',
      shortLabel: 'Misleading',
      count: metrics.potentiallyMisleadingCount,
      percentage: metrics.potentiallyMisleadingPct,
    },
    {
      classification: NOT_MISLEADING,
      label: 'Not Misleading',
      shortLabel: 'Not Misleading',
      count: metrics.notMisleadingCount,
      percentage: metrics.notMisleadingPct,
    },
  ];
}

/** Notes per period split by classification, for NotesTimeSeriesChart. Periods with no notes are omitted. */
export function computeTimeSeries(rows: OverviewRow[], granularity: TimeGranularity): TimeSeriesPoint[] {
  const buckets = new Map<string, TimeSeriesPoint>();
  for (const row of rows) {
    const key = periodKeyFor(row.date, granularity);
    let point = buckets.get(key);
    if (!point) {
      point = { periodKey: key, label: formatPeriodLabel(key, granularity), total: 0, potentiallyMisleading: 0, notMisleading: 0 };
      buckets.set(key, point);
    }
    point.total += row.count;
    if (row.classification === MISLEADING) point.potentiallyMisleading += row.count;
    else if (row.classification === NOT_MISLEADING) point.notMisleading += row.count;
  }
  return Array.from(buckets.values()).sort((a, b) => a.periodKey.localeCompare(b.periodKey));
}

export interface CreatorPeriod {
  periodKey: string;
  label: string;
  AI: number;
  Human: number;
  total: number;
}

/** Notes per period split AI/Human. Fills empty periods between the first and last key with zeros. */
export function bucketByCreator(
  rows: Array<{ date: string; creatorType: CreatorType; count: number }>,
  granularity: TimeGranularity,
  from: string,
  to: string,
): CreatorPeriod[] {
  const buckets = new Map<string, CreatorPeriod>();
  for (const key of periodKeysBetween(from, to, granularity)) {
    buckets.set(key, { periodKey: key, label: formatPeriodLabel(key, granularity), AI: 0, Human: 0, total: 0 });
  }
  for (const row of rows) {
    const bucket = buckets.get(periodKeyFor(row.date, granularity));
    if (!bucket) continue;
    bucket[row.creatorType] += row.count;
    bucket.total += row.count;
  }
  return Array.from(buckets.values());
}

/** Every period key from `from` to `to`, inclusive (capped at 5,000 keys). */
export function periodKeysBetween(from: string, to: string, granularity: TimeGranularity): string[] {
  if (!from || !to || from > to) return [];
  const keys: string[] = [];
  const cursor = new Date(`${from}T00:00:00Z`);
  const end = new Date(`${to}T00:00:00Z`);
  while (cursor <= end && keys.length < 5000) {
    const key = periodKeyFor(cursor.toISOString().slice(0, 10), granularity);
    if (keys[keys.length - 1] !== key) keys.push(key);
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return keys;
}

/** Writes rows as CSV with a UTF-8 BOM. Values are codes and counts, so no quoting is needed. */
export function exportAggregateCsv<Row extends object>(rows: Row[], columns: Array<keyof Row>, filename: string): void {
  const csv = [
    columns.join(','),
    ...rows.map((row) => columns.map((column) => String(row[column])).join(',')),
  ].join('\r\n');
  const blob = new Blob([`﻿${csv}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Delay revocation for browsers that start the download asynchronously.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
