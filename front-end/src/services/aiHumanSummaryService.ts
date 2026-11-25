/**
 * Aggregated, seven-day research extract. This does not represent all Community Notes.
 * Kept separate from the 1,000-note detail data used by the other dashboard tabs.
 */
export const AI_HUMAN_SUMMARY_URL = '/data/community_notes_dashboard_summary.json';

export const CREATOR_TYPES = ['AI', 'Human'] as const;
export type CreatorType = (typeof CREATOR_TYPES)[number];
export type CreatorFilter = CreatorType | 'All';
export type ResearchClassification =
  | 'MISINFORMED_OR_POTENTIALLY_MISLEADING'
  | 'NOT_MISLEADING';
export type ClassificationFilter = ResearchClassification | 'All';

export interface DailyCountRow {
  date: string;
  creator_type: CreatorType;
  classification: ResearchClassification;
  count: number;
}

export interface AiHumanSummary {
  totalNotes: number;
  creatorCounts: Record<CreatorType, number>;
  dailyCounts: DailyCountRow[];
  periodStart: string;
  periodEnd: string;
}

export interface SummaryFilters {
  from: string;
  to: string;
  creator: CreatorFilter;
  classification: ClassificationFilter;
}

const CLASSIFICATIONS = [
  'MISINFORMED_OR_POTENTIALLY_MISLEADING',
  'NOT_MISLEADING',
] as const;

export function isAiHumanSummary(value: unknown): value is AiHumanSummary {
  if (!value || typeof value !== 'object') return false;
  const s = value as Partial<AiHumanSummary>;
  if (
    !Number.isSafeInteger(s.totalNotes) || (s.totalNotes ?? -1) < 0 ||
    !s.creatorCounts ||
    !Number.isSafeInteger(s.creatorCounts.AI) ||
    !Number.isSafeInteger(s.creatorCounts.Human) ||
    typeof s.periodStart !== 'string' || typeof s.periodEnd !== 'string' ||
    s.periodStart > s.periodEnd ||
    !Array.isArray(s.dailyCounts)
  ) return false;

  const totals: Record<CreatorType, number> = { AI: 0, Human: 0 };
  const uniqueRows = new Set<string>();
  for (const row of s.dailyCounts) {
    if (
      !row || typeof row.date !== 'string' ||
      row.date < s.periodStart || row.date > s.periodEnd ||
      !CREATOR_TYPES.includes(row.creator_type) ||
      !CLASSIFICATIONS.includes(row.classification) ||
      !Number.isSafeInteger(row.count) || row.count < 0
    ) return false;
    const key = `${row.date}:${row.creator_type}:${row.classification}`;
    if (uniqueRows.has(key)) return false;
    uniqueRows.add(key);
    totals[row.creator_type] += row.count;
  }
  return (
    totals.AI === s.creatorCounts.AI &&
    totals.Human === s.creatorCounts.Human &&
    totals.AI + totals.Human === s.totalNotes
  );
}

export async function loadAiHumanSummary(): Promise<AiHumanSummary> {
  const response = await fetch(AI_HUMAN_SUMMARY_URL, { headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error(`Summary data could not be loaded (HTTP ${response.status}).`);
  const data: unknown = await response.json();
  if (!isAiHumanSummary(data)) throw new Error('The summary data is missing fields or has inconsistent totals.');
  return data;
}

export function filterSummaryRows(summary: AiHumanSummary, filters: SummaryFilters): DailyCountRow[] {
  if (filters.from > filters.to) return [];
  return summary.dailyCounts.filter((row) =>
    row.date >= filters.from && row.date <= filters.to &&
    (filters.creator === 'All' || row.creator_type === filters.creator) &&
    (filters.classification === 'All' || row.classification === filters.classification)
  );
}

export function sumByCreator(rows: DailyCountRow[]): Record<CreatorType, number> {
  return rows.reduce<Record<CreatorType, number>>((result, row) => {
    result[row.creator_type] += row.count;
    return result;
  }, { AI: 0, Human: 0 });
}

export function sumByClassification(rows: DailyCountRow[]): Record<ResearchClassification, number> {
  return rows.reduce<Record<ResearchClassification, number>>((result, row) => {
    result[row.classification] += row.count;
    return result;
  }, { MISINFORMED_OR_POTENTIALLY_MISLEADING: 0, NOT_MISLEADING: 0 });
}

export function exportSummaryCsv(rows: DailyCountRow[]): void {
  const headers = ['date', 'creator_type', 'classification', 'count'];
  const csv = [
    headers.join(','),
    ...rows.map((row) => [row.date, row.creator_type, row.classification, row.count].join(',')),
  ].join('\r\n');
  const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'community_notes_ai_human_filtered_summary.csv';
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Delay revocation for browsers that start the download asynchronously.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
