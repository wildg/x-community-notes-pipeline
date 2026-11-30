import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { BarChart3, Download, Info, RefreshCcw } from 'lucide-react';
import {
  AggregateFilters,
  bucketByCreator,
  CorpusAggregate,
  exportAggregateCsv,
  filterAggregateRows,
  loadCorpusOverview,
  MISLEADING,
  NOT_MISLEADING,
  OverviewRow,
  STATUSES,
  sumBy,
} from '../../services/corpusAggregateService';
import { formatStatusLabel } from '../../services/labels';
import { CREATOR_TYPES, CreatorFilter, NoteClassification, TimeGranularity } from '../../types/communityNotes';
import { PeriodBarChart } from '../common/PeriodBarChart';

const formatCount = (value: number) => value.toLocaleString('en-CA');
const pct = (part: number, total: number) => total > 0 ? `${(part / total * 100).toFixed(1)}%` : '—';

const STATUS_COLORS: Record<string, string> = {
  CURRENTLY_RATED_HELPFUL: 'bg-emerald-600',
  CURRENTLY_RATED_NOT_HELPFUL: 'bg-rose-600',
  NEEDS_MORE_RATINGS: 'bg-slate-400',
  NO_STATUS: 'bg-slate-200',
};

function SummaryCard({ label, value, caption, accent }: {
  label: string;
  value: number;
  caption: string;
  accent?: 'teal' | 'blue';
}) {
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <div className={`mt-2 text-3xl font-bold tabular-nums ${accent === 'teal' ? 'text-teal-700' : accent === 'blue' ? 'text-blue-700' : 'text-navy-900'}`}>
        {formatCount(value)}
      </div>
      <p className="mt-1.5 text-xs text-slate-500">{caption}</p>
    </div>
  );
}

function Panel({ title, subtitle, children }: {
  title: string; subtitle: string; children: ReactNode;
}) {
  return (
    <section className="rounded-md border border-slate-200 bg-white p-5 sm:p-6">
      <h3 className="text-base font-semibold text-navy-900">{title}</h3>
      <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
      <div className="mt-5">{children}</div>
    </section>
  );
}

function CreatorDonut({ ai, human }: { ai: number; human: number }) {
  const total = ai + human;
  const aiShare = total ? ai / total * 100 : 0;
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:justify-around">
      <div
        role="img"
        aria-label={`AI ${formatCount(ai)}, Human ${formatCount(human)}; of ${formatCount(total)} selected notes`}
        className="relative h-48 w-48 shrink-0 rounded-full"
        style={{ background: total ? `conic-gradient(#0f766e 0% ${aiShare}%, #2563eb ${aiShare}% 100%)` : '#e2e8f0' }}
      >
        <div className="absolute inset-7 flex flex-col items-center justify-center rounded-full bg-white">
          <span className="text-[11px] uppercase text-slate-500">Filtered notes</span>
          <span className="text-2xl font-bold tabular-nums text-navy-900">{formatCount(total)}</span>
        </div>
      </div>
      <div className="w-full max-w-xs space-y-3 text-sm">
        {[{ label: 'AI', value: ai, color: 'bg-teal-700' }, { label: 'Human', value: human, color: 'bg-blue-600' }].map((item) => (
          <div key={item.label} className="flex items-center justify-between gap-4 rounded-md border border-slate-200 p-3">
            <span className="flex items-center gap-2 text-slate-700"><span className={`h-3 w-3 rounded-sm ${item.color}`} />{item.label}</span>
            <span className="font-semibold tabular-nums">{formatCount(item.value)} <span className="ml-1 text-xs font-normal text-slate-500">({pct(item.value, total)})</span></span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ClassificationComparison({ rows }: { rows: OverviewRow[] }) {
  return (
    <div className="space-y-6">
      {CREATOR_TYPES.map((creator) => {
        const counts = sumBy(rows.filter((row) => row.creatorType === creator), 'classification');
        const misleading = counts[MISLEADING] ?? 0;
        const notMisleading = counts[NOT_MISLEADING] ?? 0;
        const total = misleading + notMisleading;
        return (
          <div key={creator}>
            <div className="flex justify-between items-baseline gap-3 mb-2">
              <h4 className="text-sm font-semibold text-navy-900">{creator} notes</h4>
              <span className="text-xs text-slate-500">{formatCount(total)} notes</span>
            </div>
            <div role="img" aria-label={`${creator}: ${formatCount(misleading)} potentially misleading and ${formatCount(notMisleading)} not misleading`} className="h-5 w-full rounded-sm overflow-hidden bg-slate-100 flex">
              <div className="bg-amber-600 h-full" style={{width:`${total ? misleading / total * 100 : 0}%`}}/>
              <div className="bg-sky-600 h-full" style={{width:`${total ? notMisleading / total * 100 : 0}%`}}/>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-3 text-xs text-slate-600">
              <div><span className="inline-block h-2.5 w-2.5 bg-amber-600 mr-1.5"/>Potentially misleading: <strong className="text-slate-900">{formatCount(misleading)}</strong> ({pct(misleading, total)})</div>
              <div><span className="inline-block h-2.5 w-2.5 bg-sky-600 mr-1.5"/>Not misleading: <strong className="text-slate-900">{formatCount(notMisleading)}</strong> ({pct(notMisleading, total)})</div>
            </div>
          </div>
        );
      })}
      <p className="border-t border-slate-200 pt-3 text-xs text-slate-500">
        These values describe the author-selected note classification, <strong>not</strong> final Community Notes helpfulness ratings.
      </p>
    </div>
  );
}

function StatusComparison({ rows }: { rows: OverviewRow[] }) {
  return (
    <div className="space-y-6">
      {CREATOR_TYPES.map((creator) => {
        const counts = sumBy(rows.filter((row) => row.creatorType === creator), 'status');
        const total = STATUSES.reduce((acc, status) => acc + (counts[status] ?? 0), 0);
        return (
          <div key={creator}>
            <div className="flex justify-between items-baseline gap-3 mb-2">
              <h4 className="text-sm font-semibold text-navy-900">{creator} notes</h4>
              <span className="text-xs text-slate-500">{formatCount(total)} notes</span>
            </div>
            <div role="img" aria-label={`${creator} status mix: ${STATUSES.map((s) => `${formatStatusLabel(s)} ${formatCount(counts[s] ?? 0)}`).join(', ')}`} className="h-5 w-full rounded-sm overflow-hidden bg-slate-100 flex">
              {STATUSES.map((status) => (
                <div key={status} className={`${STATUS_COLORS[status]} h-full`} style={{ width: `${total ? (counts[status] ?? 0) / total * 100 : 0}%` }} title={`${formatStatusLabel(status)}: ${formatCount(counts[status] ?? 0)}`} />
              ))}
            </div>
            <div className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-600">
              {STATUSES.map((status) => (
                <div key={status}>
                  <span className={`inline-block h-2.5 w-2.5 mr-1.5 ${STATUS_COLORS[status]}`} />
                  {formatStatusLabel(status)}: <strong className="text-slate-900">{formatCount(counts[status] ?? 0)}</strong> ({pct(counts[status] ?? 0, total)})
                </div>
              ))}
            </div>
          </div>
        );
      })}
      <p className="border-t border-slate-200 pt-3 text-xs text-slate-500">
        Status is each note's Community Notes status on the snapshot date. Newer notes have had less time to collect ratings, so compare like-for-like date ranges. "No status" means the note is missing from the status history file.
      </p>
    </div>
  );
}

interface PageFilters {
  from: string;
  to: string;
  creator: CreatorFilter;
  classification: 'All' | NoteClassification;
}

/** AI vs. Human comparison over the full corpus. Loads corpus_overview.json itself. */
export function AiHumanPage() {
  const [data, setData] = useState<CorpusAggregate<OverviewRow> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [granularity, setGranularity] = useState<TimeGranularity>('week');
  const [filters, setFilters] = useState<PageFilters>({from:'',to:'',creator:'All',classification:'All'});

  // AI notes only exist from first_ai_date, so the default range starts on that month.
  const aiStart = data ? `${data.meta.first_ai_date.slice(0, 7)}-01` : '';
  const defaultFilters = (loaded: CorpusAggregate<OverviewRow>): PageFilters => ({
    from: `${loaded.meta.first_ai_date.slice(0, 7)}-01`,
    to: loaded.meta.period_end,
    creator: 'All',
    classification: 'All',
  });

  useEffect(() => {
    let alive = true;
    loadCorpusOverview().then((loaded) => {
      if (!alive) return;
      setData(loaded);
      setFilters(defaultFilters(loaded));
    }).catch((err: unknown) => {
      if (alive) setError(err instanceof Error ? err.message : 'Unable to load the corpus summary.');
    });
    return () => { alive = false; };
  }, []);

  const rows = useMemo(() => {
    if (!data) return [];
    const aggregateFilters: AggregateFilters = {
      from: filters.from, to: filters.to, creatorType: filters.creator, classification: filters.classification,
    };
    return filterAggregateRows(data.rows, aggregateFilters);
  }, [data, filters]);
  const counts = useMemo(() => sumBy(rows, 'creatorType'), [rows]);
  const ai = counts.AI ?? 0;
  const human = counts.Human ?? 0;
  const total = ai + human;
  const periods = useMemo(() => bucketByCreator(rows, granularity, filters.from, filters.to), [rows, granularity, filters.from, filters.to]);
  const hasDateError = filters.from > filters.to;

  if (error) return (
    <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-sm text-red-700">
      Unable to load AI vs. Human summary. {error}
    </div>
  );
  if (!data) return <div className="rounded-md border border-slate-200 bg-white p-8 text-sm text-slate-600">Loading the corpus summary…</div>;

  const { meta } = data;
  const reset = () => setFilters(defaultFilters(data));
  const showAllDates = () => setFilters((v) => ({ ...v, from: meta.period_start, to: meta.period_end }));
  return (
    <div className="space-y-5">
      <div className="flex items-start gap-3 rounded-md border border-navy-100 bg-navy-50 px-4 py-3 text-xs text-navy-900" role="note">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-navy-700"/>
        <p className="leading-relaxed">
          <strong>Full corpus:</strong> {formatCount(meta.total_notes)} notes in the {meta.snapshot_date} snapshot ({meta.period_start} to {meta.period_end}). The first AI-labeled note is from {meta.first_ai_date}, so the default range starts that month. AI/Human is the author's enrollment on the snapshot date (an enrollment-derived research label), not independently verified authorship or enrollment at the time of writing.
        </p>
      </div>
      <section className="rounded-md border border-slate-200 bg-white p-5" aria-label="AI vs Human filters">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <label className="block text-xs font-semibold text-navy-900">From date
            <input type="date" value={filters.from} min={meta.period_start} max={meta.period_end} onChange={e => setFilters(v => ({...v,from:e.target.value}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900" />
          </label>
          <label className="block text-xs font-semibold text-navy-900">To date
            <input type="date" value={filters.to} min={meta.period_start} max={meta.period_end} onChange={e => setFilters(v => ({...v,to:e.target.value}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900" />
          </label>
          <label className="block text-xs font-semibold text-navy-900">Creator type
            <select value={filters.creator} onChange={e => setFilters(v => ({...v,creator:e.target.value as CreatorFilter}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900">
              <option value="All">All creators</option><option value="AI">AI</option><option value="Human">Human</option>
            </select>
          </label>
          <label className="block text-xs font-semibold text-navy-900">Note classification
            <select value={filters.classification} onChange={e => setFilters(v => ({...v,classification:e.target.value as PageFilters['classification']}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900">
              <option value="All">All classifications</option>
              <option value={MISLEADING}>Potentially misleading</option>
              <option value={NOT_MISLEADING}>Not misleading</option>
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button type="button" onClick={reset} className="inline-flex items-center gap-1.5 h-9 border border-slate-300 rounded-md px-3 text-xs font-semibold text-navy-900 hover:bg-slate-50"><RefreshCcw className="h-3.5 w-3.5"/>Reset filters</button>
          <button type="button" onClick={showAllDates} disabled={filters.from === meta.period_start && filters.to === meta.period_end} className="inline-flex items-center gap-1.5 h-9 border border-slate-300 rounded-md px-3 text-xs font-semibold text-navy-900 hover:bg-slate-50 disabled:opacity-40">All dates (from {meta.period_start.slice(0, 4)})</button>
          <button type="button" disabled={rows.length===0} onClick={() => exportAggregateCsv(rows, ['date', 'creatorType', 'classification', 'status', 'count'], 'community_notes_ai_human_filtered_summary.csv')} className="inline-flex items-center gap-1.5 h-9 bg-navy-900 disabled:opacity-40 rounded-md px-3 text-xs font-semibold text-white hover:bg-navy-800"><Download className="h-3.5 w-3.5"/>Export filtered CSV ({formatCount(rows.length)} rows)</button>
          <span className="text-xs text-slate-500">{formatCount(total)} of {formatCount(meta.total_notes)} notes in active filters</span>
        </div>
        {hasDateError && <p role="alert" className="mt-3 text-xs text-red-700">The start date must not be after the end date.</p>}
      </section>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <SummaryCard label="Total notes" value={total} caption={`${pct(total, meta.total_notes)} of the full corpus`} />
        <SummaryCard label="AI-labeled notes" value={ai} caption={`${pct(ai, total)} of filtered notes`} accent="teal" />
        <SummaryCard label="Human-labeled notes" value={human} caption={`${pct(human, total)} of filtered notes`} accent="blue" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-5">
          <Panel title="AI vs. Human Share" subtitle="Share of notes in the selected date range and filters."><CreatorDonut ai={ai} human={human}/></Panel>
        </div>
        <div className="xl:col-span-7">
          <Panel title="Note Creation Over Time" subtitle={`AI and Human notes per ${granularity}, ${filters.from} to ${filters.to} (stacked totals).`}>
            <PeriodBarChart periods={periods} granularity={granularity} onGranularityChange={setGranularity} />
          </Panel>
        </div>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Panel title="Status by Creator Type" subtitle="Community Notes status on the snapshot date, shown separately for AI and Human notes."><StatusComparison rows={rows}/></Panel>
        <Panel title="Classification by Creator Type" subtitle="Author-selected classifications, shown separately for AI and Human notes."><ClassificationComparison rows={rows}/></Panel>
      </div>
      <section className="rounded-md border border-slate-200 bg-white p-5 text-xs text-slate-600 leading-relaxed">
        <div className="flex gap-2 items-start"><BarChart3 className="h-4 w-4 shrink-0 text-slate-500"/><div><strong className="text-navy-900">Method and limitations.</strong> Counts are summed from <code>corpus_overview.json</code>, built from the {meta.snapshot_date} corpus by <code>local/build_dashboard_data.py</code>. The corpus is current state only: there is no version history, and deleted notes are absent. Periods use the note's UTC creation date. Creator type is the author's enrollment on the snapshot date. {aiStart && filters.from < aiStart ? 'Periods before the first AI note show Human notes only.' : ''}</div></div>
      </section>
    </div>
  );
}
