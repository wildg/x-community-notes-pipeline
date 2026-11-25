import {useEffect, useMemo, useState} from 'react';
import type {ReactNode} from 'react';
import {BarChart3, Download, Info, Languages, RefreshCcw, Tags} from 'lucide-react';
import {
  downloadLanguageTopicCsv, filterLanguageTopicRows, groupCount, loadLanguageTopicSummary,
} from '../../services/languageTopicSummaryService';
import type {LanguageTopicFilters, LanguageTopicRow, LanguageTopicSummary} from '../../services/languageTopicSummaryService';

const fmt = (n:number) => n.toLocaleString('en-CA');
const percent = (n:number, whole:number) => whole ? `${(n/whole*100).toFixed(1)}%` : '—';

const languageNames:Record<string,string> = {
  ar:'Arabic', de:'German', en:'English', es:'Spanish', fr:'French', ja:'Japanese', pt:'Portuguese',
  tr:'Turkish', und:'Undetermined', it:'Italian', pl:'Polish', ru:'Russian', zh:'Chinese', hi:'Hindi',
  ko:'Korean', nl:'Dutch', id:'Indonesian', he:'Hebrew', fa:'Persian', sv:'Swedish', vi:'Vietnamese',
  th:'Thai', el:'Greek', ta:'Tamil', hbs:'Serbo-Croatian', cs:'Czech', ca:'Catalan',
};
const prettyLanguage = (code:string) => languageNames[code] ? `${languageNames[code]} (${code})` : code.toUpperCase();
const prettyTopic = (topic:string) => topic.split('_').map(w=>w[0]?.toUpperCase()+w.slice(1)).join(' ');

function Panel({title, subtitle, children}:{title:string;subtitle:string;children:ReactNode}) {
  return <section className="rounded-lg border border-slate-200 bg-white px-5 py-5 sm:px-6">
    <h3 className="text-base font-semibold text-navy-900">{title}</h3>
    <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
    <div className="mt-5">{children}</div>
  </section>;
}
function StatCard({label,value,note,icon}:{label:string;value:string;note:string;icon:ReactNode}) {
  return <div className="rounded-lg border border-slate-200 bg-white p-5">
    <div className="flex items-center justify-between gap-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
      <span>{label}</span><span className="text-navy-700">{icon}</span>
    </div>
    <div className="mt-2 text-3xl font-bold text-navy-900 tabular-nums">{value}</div>
    <p className="mt-1.5 text-xs text-slate-500">{note}</p>
  </div>;
}

type DistributionRow = {key:string;total:number;AI:number;Human:number};
function RankedBars({rows,titleForKey,denominator,emptyText}:{
  rows:DistributionRow[];titleForKey:(s:string)=>string;denominator:number;emptyText:string;
}) {
  if (!rows.length) return <p className="text-sm text-slate-500 py-5">{emptyText}</p>;
  const max = Math.max(...rows.map(r=>r.total),1);
  return <div className="space-y-4">
    {rows.map(row=><div key={row.key}>
      <div className="mb-1.5 flex justify-between items-center gap-3 text-xs sm:text-sm">
        <span className="font-medium text-slate-800 break-words" title={row.key}>{titleForKey(row.key)}</span>
        <span className="whitespace-nowrap text-slate-700 tabular-nums font-semibold">{fmt(row.total)} <span className="text-xs font-normal text-slate-500">({percent(row.total,denominator)})</span></span>
      </div>
      <div className="w-full bg-slate-100 rounded-sm h-3.5 overflow-hidden" aria-label={`${titleForKey(row.key)}: ${row.total} notes (${row.AI} AI, ${row.Human} Human)`} role="img">
        <div className="flex h-full" style={{width:`${row.total/max*100}%`}}>
          {row.AI>0 && <div className="h-full bg-teal-600" style={{width:`${row.AI/row.total*100}%`}} title={`AI: ${fmt(row.AI)}`}/>}
          {row.Human>0 && <div className="h-full bg-blue-600" style={{width:`${row.Human/row.total*100}%`}} title={`Human: ${fmt(row.Human)}`}/>}
        </div>
      </div>
    </div>)}
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600 pt-2">
      <span><span className="inline-block w-2.5 h-2.5 bg-teal-600 mr-1.5"/>AI-labeled</span>
      <span><span className="inline-block w-2.5 h-2.5 bg-blue-600 mr-1.5"/>Human-labeled</span>
    </div>
  </div>;
}

function DayChart({rows, from, to}:{rows:LanguageTopicRow[];from:string;to:string}) {
  const daily = groupCount(rows,'date');
  // Render the full filtered date span, including dates with zero matching notes.
  const days:string[] = [];
  const begin = new Date(`${from}T00:00:00Z`).getTime();
  const end = new Date(`${to}T00:00:00Z`).getTime();
  if (Number.isFinite(begin) && Number.isFinite(end) && begin<=end) {
    for (let ms=begin;ms<=end && days.length<32;ms+=86400000) days.push(new Date(ms).toISOString().slice(0,10));
  }
  if (!days.length) return <p className="text-sm text-slate-500">Choose a valid date range.</p>;
  const byDate = new Map(daily.map(r=>[r.key,r]));
  const points = days.map(date=>byDate.get(date) ?? {key:date,total:0,AI:0,Human:0});
  const max=Math.max(1,...points.map(p=>p.total));
  return <div>
    <div className="h-56 sm:h-64 flex items-end gap-3 sm:gap-5 border-b border-slate-200 pt-4 px-2" role="img" aria-label="Daily AI versus Human-labeled note volume for selected filters">
      {points.map(p=><div key={p.key} className="flex-1 min-w-0 h-full flex flex-col justify-end items-center gap-1" title={`${p.key}: ${fmt(p.total)} notes (${fmt(p.AI)} AI, ${fmt(p.Human)} Human)`}>
        <span className="text-[10px] text-slate-600 tabular-nums">{fmt(p.total)}</span>
        <div className="w-full max-w-16 flex flex-col justify-end rounded-t-sm overflow-hidden" style={{height:`${p.total/max*87}%`}}>
          {p.Human>0 && <div className="bg-blue-600" style={{height:`${p.Human/p.total*100}%`}}/>}
          {p.AI>0 && <div className="bg-teal-600" style={{height:`${p.AI/p.total*100}%`}}/>}
        </div>
      </div>)}
    </div>
    <div className="flex gap-3 sm:gap-5 mt-2 px-2">
      {points.map(p=><span key={p.key} className="flex-1 min-w-0 text-center text-[10px] sm:text-xs text-slate-500">{p.key.slice(5)}</span>)}
    </div>
    <p className="text-xs text-slate-500 mt-3">Daily totals respond to all selected filters. Hover over each bar for AI/Human counts.</p>
  </div>;
}

export function LanguageTopicPage() {
  const [summary,setSummary]=useState<LanguageTopicSummary|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState<string|null>(null);
  const [filters,setFilters]=useState<LanguageTopicFilters>({from:'',to:'',creatorType:'All',language:'All',topic:'All'});
  useEffect(()=>{
    let active=true;
    loadLanguageTopicSummary().then(data=>{
      if (!active) return;
      setSummary(data);
      setFilters({from:data.periodStart,to:data.periodEnd,creatorType:'All',language:'All',topic:'All'});
      setLoading(false);
    }).catch((err:unknown)=>{
      if (!active) return;
      setError(err instanceof Error ? err.message : 'Unknown error');setLoading(false);
    });
    return ()=>{active=false;};
  },[]);
  const filtered=useMemo(()=>summary ? filterLanguageTopicRows(summary,filters):[],[summary,filters]);
  const totals=useMemo(()=>filtered.reduce((acc,row)=>acc+row.count,0),[filtered]);
  const languageCounts=useMemo(()=>groupCount(filtered,'language').sort((a,b)=>b.total-a.total||a.key.localeCompare(b.key)),[filtered]);
  const topicCounts=useMemo(()=>groupCount(filtered,'topic').sort((a,b)=>b.total-a.total||a.key.localeCompare(b.key)),[filtered]);
  const languages=useMemo(()=>summary ? [...new Set(summary.counts.map(row=>row.language))].sort((a,b)=>prettyLanguage(a).localeCompare(prettyLanguage(b))):[],[summary]);
  const topics=useMemo(()=>summary ? [...new Set(summary.counts.map(row=>row.topic))].sort((a,b)=>prettyTopic(a).localeCompare(prettyTopic(b))):[],[summary]);
  const reset=()=>summary && setFilters({from:summary.periodStart,to:summary.periodEnd,creatorType:'All',language:'All',topic:'All'});

  if (loading) return <div className="rounded-md border border-slate-200 bg-white p-8 text-sm text-slate-600">Loading language and topic research summary…</div>;
  if (!summary || error) return <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-sm text-red-700">Unable to load language/topic summary: {error}</div>;

  return <div className="space-y-5">
    <div className="rounded-md border border-navy-100 bg-navy-50 flex items-start gap-3 px-4 py-3 text-xs leading-relaxed text-navy-900" role="note">
      <Info className="shrink-0 h-4 w-4 mt-0.5 text-navy-700"/>
      <p><strong>Separate seven-day research sample:</strong> {fmt(summary.totalNotes)} active notes, {summary.periodStart} to {summary.periodEnd}. Language codes are machine-detected and <strong>topic classifications are provisional</strong>, not verified ground truth. AI/Human is an enrollment-derived research label. This page uses aggregates, not individual notes, and is not combined with the original 1,000-note sample. No BigQuery connection is used.</p>
    </div>

    <section className="rounded-lg border border-slate-200 bg-white p-5" aria-label="Language and topic filters">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <label className="block text-xs font-semibold text-navy-900">From date
          <input type="date" value={filters.from} min={summary.periodStart} max={summary.periodEnd} onChange={e=>setFilters(f=>({...f,from:e.target.value}))} className="mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900"/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">To date
          <input type="date" value={filters.to} min={summary.periodStart} max={summary.periodEnd} onChange={e=>setFilters(f=>({...f,to:e.target.value}))} className="mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900"/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Creator type
          <select value={filters.creatorType} onChange={e=>setFilters(f=>({...f,creatorType:e.target.value as LanguageTopicFilters['creatorType']}))} className="mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900">
            <option value="All">All creators</option><option value="AI">AI</option><option value="Human">Human</option>
          </select>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Language
          <select value={filters.language} onChange={e=>setFilters(f=>({...f,language:e.target.value}))} className="mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900">
            <option value="All">All languages</option>{languages.map(l=><option key={l} value={l}>{prettyLanguage(l)}</option>)}
          </select>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Topic (provisional)
          <select value={filters.topic} onChange={e=>setFilters(f=>({...f,topic:e.target.value}))} className="mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900">
            <option value="All">All topics</option>{topics.map(t=><option key={t} value={t}>{prettyTopic(t)}</option>)}
          </select>
        </label>
      </div>
      <div className="mt-4 flex items-center flex-wrap gap-3">
        <button type="button" onClick={reset} className="inline-flex items-center gap-1.5 h-9 border border-slate-300 rounded-md px-3 text-xs font-semibold text-navy-900 hover:bg-slate-50"><RefreshCcw className="h-3.5 w-3.5"/> Reset filters</button>
        <button type="button" onClick={()=>downloadLanguageTopicCsv(filtered)} disabled={filtered.length===0} className="inline-flex items-center gap-1.5 h-9 rounded-md bg-navy-900 px-3 text-xs font-semibold text-white hover:bg-navy-800 disabled:opacity-40"><Download className="h-3.5 w-3.5"/> Export filtered CSV ({fmt(filtered.length)} rows)</button>
        <span className="text-xs text-slate-500">{fmt(totals)} of {fmt(summary.totalNotes)} notes in active filters</span>
      </div>
      {filters.from>filters.to && <p role="alert" className="text-xs text-red-700 mt-3">The start date must not be after the end date.</p>}
    </section>

    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <StatCard icon={<BarChart3 className="h-4 w-4"/>} label="Notes in selection" value={fmt(totals)} note={`${percent(totals,summary.totalNotes)} of the seven-day sample`}/>
      <StatCard icon={<Languages className="h-4 w-4"/>} label="Detected languages" value={fmt(languageCounts.length)} note="Number of language codes in filtered results"/>
      <StatCard icon={<Tags className="h-4 w-4"/>} label="Provisional topics" value={fmt(topicCounts.length)} note="Includes 'Unclear' and 'Other' labels"/>
    </div>

    <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
      <Panel title="Notes by Detected Language" subtitle="Top 10 languages in the selected sample. Includes unknown-language records when applicable.">
        <RankedBars rows={languageCounts.slice(0,10)} titleForKey={prettyLanguage} denominator={totals} emptyText="No language records match these filters."/>
      </Panel>
      <Panel title="Notes by Topic" subtitle="Top 10 preliminary topic labels in the selected sample. Interpret as exploratory classification only.">
        <RankedBars rows={topicCounts.slice(0,10)} titleForKey={prettyTopic} denominator={totals} emptyText="No topic records match these filters."/>
      </Panel>
    </div>
    <Panel title="Daily Note Creation" subtitle="AI versus Human counts by creation date, with all filters applied.">
      <DayChart rows={filtered} from={filters.from} to={filters.to}/>
    </Panel>
    <section className="rounded-lg border border-slate-200 bg-white p-5 text-xs leading-relaxed text-slate-600">
      <p className="font-semibold text-navy-900 mb-2">Method and limitations</p>
      <p>Totals are computed by summing the uploaded count rows grouped by date, enrollment-derived creator type, detected language, and preliminary topic. Each of the {fmt(summary.totalNotes)} active notes is counted once in that summary. This file does not contain note text, per-note language reliability, or per-note topic confidence, so no confidence threshold is claimed or applied. Shares and rankings describe only July 14–20, 2026 and should not be generalized to the platform. 'Undetermined' languages and 'Unclear' topics remain visible rather than being silently excluded.</p>
    </section>
  </div>;
}
