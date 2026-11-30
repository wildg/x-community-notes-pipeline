/**
 * Aggregated language/topic labels for the Phase 2 week export (July 14–20, 2026).
 * Topics have only been run on this week, so the Topic section uses this file
 * while language charts use the full corpus (corpusAggregateService.ts).
 * Every row represents a count, NOT a searchable individual note.
 * Topics are preliminary labels; no per-note confidence/reliability data exists here.
 * Built by local/build_dashboard_data.py.
 */
import { CreatorType } from '../types/communityNotes';

export const LANGUAGE_TOPIC_URL = '/data/week_topics.json';
export interface LanguageTopicRow {
  date: string;
  creatorType: CreatorType;
  language: string;
  topic: string;
  count: number;
}
export interface LanguageTopicSummary {
  totalNotes: number;
  periodStart: string;
  periodEnd: string;
  counts: LanguageTopicRow[];
  topicLabelsProvisional: boolean;
  /** topic code -> display name, from dim_topic.parquet. */
  topicNames: Record<string, string>;
}
export interface LanguageTopicFilters {
  from: string;
  to: string;
  creatorType: 'All' | CreatorType;
  language: string;
  topic: string;
}

export function validateLanguageTopicSummary(value: unknown): value is LanguageTopicSummary {
  if (!value || typeof value !== 'object') return false;
  const data = value as Partial<LanguageTopicSummary>;
  if (!Number.isSafeInteger(data.totalNotes) || (data.totalNotes ?? -1) < 0 ||
      typeof data.periodStart !== 'string' || typeof data.periodEnd !== 'string' ||
      data.periodStart > data.periodEnd || data.topicLabelsProvisional !== true ||
      !data.topicNames || typeof data.topicNames !== 'object' ||
      !Array.isArray(data.counts)) return false;
  const seen = new Set<string>();
  let total = 0;
  for (const row of data.counts) {
    if (!row || typeof row.date !== 'string' || row.date < data.periodStart || row.date > data.periodEnd ||
        (row.creatorType !== 'AI' && row.creatorType !== 'Human') ||
        typeof row.language !== 'string' || !row.language ||
        typeof row.topic !== 'string' || !row.topic ||
        !Number.isSafeInteger(row.count) || row.count <= 0) return false;
    const key = JSON.stringify([row.date,row.creatorType,row.language,row.topic]);
    if (seen.has(key)) return false;
    seen.add(key);
    total += row.count;
  }
  return total === data.totalNotes;
}

export async function loadLanguageTopicSummary(): Promise<LanguageTopicSummary> {
  const response = await fetch(LANGUAGE_TOPIC_URL, {headers: {Accept:'application/json'}});
  if (!response.ok || !response.headers.get('content-type')?.includes('json')) {
    throw new Error(`Could not load the week topic summary (HTTP ${response.status}). Run \`.venv/bin/python local/build_dashboard_data.py\` from the repo root.`);
  }
  const data: unknown = await response.json();
  if (!validateLanguageTopicSummary(data)) throw new Error('Language/topic summary failed validation (fields or totals inconsistent).');
  return data;
}

export function filterLanguageTopicRows(data: LanguageTopicSummary, filters: LanguageTopicFilters): LanguageTopicRow[] {
  if (!filters.from || !filters.to || filters.from > filters.to) return [];
  return data.counts.filter(row =>
    row.date >= filters.from && row.date <= filters.to &&
    (filters.creatorType === 'All' || row.creatorType === filters.creatorType) &&
    (filters.language === 'All' || row.language === filters.language) &&
    (filters.topic === 'All' || row.topic === filters.topic)
  );
}

export function groupCount(rows: LanguageTopicRow[], dimension: 'language' | 'topic' | 'date'): Array<{key:string; total:number; AI:number; Human:number}> {
  const map = new Map<string, {key:string;total:number;AI:number;Human:number}>();
  for (const row of rows) {
    const key = row[dimension];
    const item = map.get(key) ?? {key,total:0,AI:0,Human:0};
    item.total += row.count;
    item[row.creatorType] += row.count;
    map.set(key,item);
  }
  return Array.from(map.values());
}

export function downloadLanguageTopicCsv(rows: LanguageTopicRow[]): void {
  const content = ['date,creatorType,language,topic,count',
    ...rows.map(r=>[r.date,r.creatorType,r.language,r.topic,r.count].join(','))
  ].join('\r\n');
  const blob = new Blob(['\uFEFF',content], {type:'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'community_notes_week_topics_filtered.csv';
  document.body.appendChild(a);
  a.click(); a.remove();
  window.setTimeout(()=>URL.revokeObjectURL(url),1000);
}
