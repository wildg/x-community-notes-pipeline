import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { BarChart3, Download, Info, RefreshCcw } from 'lucide-react';
import {
  AiHumanSummary,
  ClassificationFilter,
  CreatorFilter,
  CREATOR_TYPES,
  DailyCountRow,
  exportSummaryCsv,
  filterSummaryRows,
  loadAiHumanSummary,
  ResearchClassification,
  sumByClassification,
  sumByCreator,
  SummaryFilters,
} from '../../services/aiHumanSummaryService';

const formatCount = (value: number) => value.toLocaleString('en-CA');
const pct = (part: number, total: number) => total > 0 ? `${(part / total * 100).toFixed(1)}%` : '—';
const MISLEADING: ResearchClassification = 'MISINFORMED_OR_POTENTIALLY_MISLEADING';
const NOT_MISLEADING: ResearchClassification = 'NOT_MISLEADING';

function dayLabel(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString('en-US', {
    timeZone: 'UTC', month: 'short', day: 'numeric',
  });
}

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

function DailyStackedBarChart({ rows, days }: { rows: DailyCountRow[]; days: string[] }) {
  const allDays = days.map((date) => {
    const filtered = rows.filter((r) => r.date === date);
    const counts = sumByCreator(filtered);
    return { date, ...counts, total: counts.AI + counts.Human };
  });
  const max = Math.max(1, ...allDays.map((d) => d.total));
  return (
    <>
      <div className="flex gap-4 text-xs text-slate-600">
        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 bg-teal-700"/>AI</span>
        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 bg-blue-600"/>Human</span>
      </div>
      <div className="mt-6 flex min-h-[270px] items-end gap-2 sm:gap-4 border-b border-slate-200 pb-1">
        {allDays.map((d) => (
          <div key={d.date} className="flex flex-1 min-w-0 flex-col items-center justify-end gap-1.5">
            <span className="text-[10px] sm:text-xs font-medium tabular-nums text-slate-700">{formatCount(d.total)}</span>
            <div
              role="img"
              aria-label={`${d.date}: ${formatCount(d.AI)} AI notes and ${formatCount(d.Human)} Human notes`}
              title={`${d.date}: AI ${formatCount(d.AI)}; Human ${formatCount(d.Human)}`}
              className="w-full max-w-20 flex flex-col-reverse overflow-hidden rounded-t-sm bg-slate-100"
              style={{height: `${Math.max(4, d.total / max * 210)}px`}}
            >
              {d.Human > 0 && <div className="bg-blue-600 w-full" style={{height:`${d.Human / Math.max(1,d.total) * 100}%`}}/>}
              {d.AI > 0 && <div className="bg-teal-700 w-full" style={{height:`${d.AI / Math.max(1,d.total) * 100}%`}}/>}
            </div>
            <span className="text-[10px] sm:text-xs text-slate-600 whitespace-nowrap">{dayLabel(d.date)}</span>
          </div>
        ))}
      </div>
      <p className="mt-3 text-xs text-slate-500">Hover over a bar to see its AI and Human counts. Bars reflect active filters.</p>
    </>
  );
}

function ClassificationComparison({ rows }: { rows: DailyCountRow[] }) {
  return (
    <div className="space-y-6">
      {CREATOR_TYPES.map((creator) => {
        const relevant = rows.filter((row) => row.creator_type === creator);
        const counts = sumByClassification(relevant);
        const total = counts[MISLEADING] + counts[NOT_MISLEADING];
        return (
          <div key={creator}>
            <div className="flex justify-between items-baseline gap-3 mb-2">
              <h4 className="text-sm font-semibold text-navy-900">{creator} notes</h4>
              <span className="text-xs text-slate-500">{formatCount(total)} notes</span>
            </div>
            <div role="img" aria-label={`${creator}: ${formatCount(counts[MISLEADING])} potentially misleading and ${formatCount(counts[NOT_MISLEADING])} not misleading`} className="h-5 w-full rounded-sm overflow-hidden bg-slate-100 flex">
              <div className="bg-amber-600 h-full" style={{width:`${total ? counts[MISLEADING] / total * 100 : 0}%`}}/>
              <div className="bg-sky-600 h-full" style={{width:`${total ? counts[NOT_MISLEADING] / total * 100 : 0}%`}}/>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-3 text-xs text-slate-600">
              <div><span className="inline-block h-2.5 w-2.5 bg-amber-600 mr-1.5"/>Potentially misleading: <strong className="text-slate-900">{formatCount(counts[MISLEADING])}</strong> ({pct(counts[MISLEADING], total)})</div>
              <div><span className="inline-block h-2.5 w-2.5 bg-sky-600 mr-1.5"/>Not misleading: <strong className="text-slate-900">{formatCount(counts[NOT_MISLEADING])}</strong> ({pct(counts[NOT_MISLEADING], total)})</div>
            </div>
          </div>
        );
      })}
      <p className="border-t border-slate-200 pt-3 text-xs text-slate-500">
        These values describe the author-selected note classification, <strong>not</strong> final Community Notes helpfulness ratings. Zero means no records in this sample/filter, not proof of platform-wide behavior.
      </p>
    </div>
  );
}

export function AiHumanPage() {
  const [summary, setSummary] = useState<AiHumanSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState<SummaryFilters>({from:'',to:'',creator:'All',classification:'All'});

  useEffect(() => {
    let alive = true;
    loadAiHumanSummary().then((data) => {
      if (!alive) return;
      setSummary(data);
      setFilters({ from:data.periodStart, to:data.periodEnd, creator:'All', classification:'All'});
      setLoading(false);
    }).catch((err: unknown) => {
      if (!alive) return;
      setError(err instanceof Error ? err.message : 'Unable to load research summary.');
      setLoading(false);
    });
    return () => { alive = false; };
  }, []);

  const rows = useMemo(() => summary ? filterSummaryRows(summary, filters) : [], [summary, filters]);
  const counts = useMemo(() => sumByCreator(rows), [rows]);
  const total = counts.AI + counts.Human;
  const allDays = useMemo(() => {
    if (!summary) return [];
    return [...new Set(summary.dailyCounts.map(r => r.date))].filter(d => d >= filters.from && d <= filters.to).sort();
  }, [summary, filters.from, filters.to]);
  const hasDateError = filters.from > filters.to;

  if (loading) return <div className="rounded-md border border-slate-200 bg-white p-8 text-sm text-slate-600">Loading AI vs. Human sample summary…</div>;
  if (error || !summary) return (
    <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-sm text-red-700">
      Unable to load AI vs. Human summary. {error}
    </div>
  );

  const reset = () => setFilters({from:summary.periodStart,to:summary.periodEnd,creator:'All',classification:'All'});
  return (
    <div className="space-y-5">
      <div className="flex items-start gap-3 rounded-md border border-navy-100 bg-navy-50 px-4 py-3 text-xs text-navy-900" role="note">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-navy-700"/>
        <p className="leading-relaxed">
          <strong>Separate seven-day research extract:</strong> {formatCount(summary.totalNotes)} active notes, {summary.periodStart} to {summary.periodEnd}. These are aggregated counts, not individual searchable records; they are <strong>not combined</strong> with the separate 1,000-note dataset shown in the other three pages. AI/Human is the research team's enrollment-derived label, not independently verified authorship. No BigQuery connection is used.
        </p>
      </div>
      <section className="rounded-md border border-slate-200 bg-white p-5" aria-label="AI vs Human filters">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <label className="block text-xs font-semibold text-navy-900">From date
            <input type="date" value={filters.from} min={summary.periodStart} max={summary.periodEnd} onChange={e => setFilters(v => ({...v,from:e.target.value}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900" />
          </label>
          <label className="block text-xs font-semibold text-navy-900">To date
            <input type="date" value={filters.to} min={summary.periodStart} max={summary.periodEnd} onChange={e => setFilters(v => ({...v,to:e.target.value}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900" />
          </label>
          <label className="block text-xs font-semibold text-navy-900">Creator type
            <select value={filters.creator} onChange={e => setFilters(v => ({...v,creator:e.target.value as CreatorFilter}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900">
              <option value="All">All creators</option><option value="AI">AI</option><option value="Human">Human</option>
            </select>
          </label>
          <label className="block text-xs font-semibold text-navy-900">Note classification
            <select value={filters.classification} onChange={e => setFilters(v => ({...v,classification:e.target.value as ClassificationFilter}))} className="mt-2 w-full h-10 rounded-md border border-slate-300 px-3 text-sm font-normal text-slate-900">
              <option value="All">All classifications</option>
              <option value={MISLEADING}>Potentially misleading</option>
              <option value={NOT_MISLEADING}>Not misleading</option>
            </select>
          </label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button type="button" onClick={reset} className="inline-flex items-center gap-1.5 h-9 border border-slate-300 rounded-md px-3 text-xs font-semibold text-navy-900 hover:bg-slate-50"><RefreshCcw className="h-3.5 w-3.5"/>Reset filters</button>
          <button type="button" disabled={rows.length===0} onClick={() => exportSummaryCsv(rows)} className="inline-flex items-center gap-1.5 h-9 bg-navy-900 disabled:opacity-40 rounded-md px-3 text-xs font-semibold text-white hover:bg-navy-800"><Download className="h-3.5 w-3.5"/>Export filtered CSV ({rows.length} rows)</button>
          <span className="text-xs text-slate-500">{formatCount(total)} of {formatCount(summary.totalNotes)} notes in active filters</span>
        </div>
        {hasDateError && <p role="alert" className="mt-3 text-xs text-red-700">The start date must not be after the end date.</p>}
      </section>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <SummaryCard label="Total notes" value={total} caption={`${pct(total, summary.totalNotes)} of this seven-day sample`} />
        <SummaryCard label="AI-labeled notes" value={counts.AI} caption={`${pct(counts.AI, total)} of filtered notes`} accent="teal" />
        <SummaryCard label="Human-labeled notes" value={counts.Human} caption={`${pct(counts.Human, total)} of filtered notes`} accent="blue" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-5">
          <Panel title="AI vs. Human Share" subtitle="Percentage of notes in the selected date range and filters."><CreatorDonut ai={counts.AI} human={counts.Human}/></Panel>
        </div>
        <div className="xl:col-span-7">
          <Panel title="Note Creation by Day" subtitle="Daily AI and Human counts for July 14–20, 2026 (stacked totals)."><DailyStackedBarChart rows={rows} days={allDays}/></Panel>
        </div>
      </div>
      <Panel title="Classification by Creator Type" subtitle="Author-selected classifications within the seven-day extract, shown separately for AI and Human notes."><ClassificationComparison rows={rows}/></Panel>
      <section className="rounded-md border border-slate-200 bg-white p-5 text-xs text-slate-600 leading-relaxed">
        <div className="flex gap-2 items-start"><BarChart3 className="h-4 w-4 shrink-0 text-slate-500"/><div><strong className="text-navy-900">Method and limitations.</strong> Counts are summed from the uploaded aggregated JSON after excluding non-current/deleted notes during source preparation. Daily groupings are based on note creation date, and creator type is an enrollment-derived research label. The source extract spans one week only. Missing creator/classification combinations are shown as zero within this extract, not estimated. This page cannot show note-level records, publication outcomes, or helpfulness ratings from these aggregate counts.</div></div>
      </section>
    </div>
  );
}
