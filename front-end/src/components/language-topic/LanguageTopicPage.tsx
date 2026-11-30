import {useEffect, useMemo, useState} from 'react';
import type {ReactNode} from 'react';
import {BarChart3, Download, Info, Languages, RefreshCcw, Tags} from 'lucide-react';
import {
  bucketByCreator, CorpusAggregate, exportAggregateCsv, filterAggregateRows, LanguageRow, loadCorpusLanguage, totalCount,
} from '../../services/corpusAggregateService';
import {
  downloadLanguageTopicCsv, filterLanguageTopicRows, groupCount, loadLanguageTopicSummary,
} from '../../services/languageTopicSummaryService';
import type {LanguageTopicFilters, LanguageTopicRow, LanguageTopicSummary} from '../../services/languageTopicSummaryService';
import {formatLanguageLabel} from '../../services/labels';
import type {CreatorFilter, TimeGranularity} from '../../types/communityNotes';
import {PeriodBarChart} from '../common/PeriodBarChart';

const fmt = (n:number) => n.toLocaleString('en-CA');
const percent = (n:number, whole:number) => whole ? `${(n/whole*100).toFixed(1)}%` : '—';
const prettyTopic = (topic:string) => topic.split('_').map(w=>w[0]?.toUpperCase()+w.slice(1)).join(' ');

function Panel({title, subtitle, children}:{title:string;subtitle:string;children:ReactNode}) {
  return <section className="rounded-lg border border-slate-200 bg-white p-5 sm:p-6">
    <h3 className="text-base font-semibold text-navy-900">{title}</h3>
    <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
    <div className="mt-5">{children}</div>
  </section>;
}

function StatCard({label,value,note,icon}:{label:string;value:string;note:string;icon:ReactNode}) {
  return <div className="rounded-lg border border-slate-200 bg-white p-5">
    <div className="flex justify-between gap-2 text-slate-500"><p className="text-[11px] font-semibold uppercase tracking-wide">{label}</p>{icon}</div>
    <p className="mt-2 text-3xl font-bold text-navy-900 tabular-nums">{value}</p>
    <p className="mt-1.5 text-xs text-slate-500">{note}</p>
  </div>;
}

function SectionHeading({title, badge, children}:{title:string;badge:string;children:ReactNode}) {
  return <div className="flex flex-col gap-1 border-b border-slate-200 pb-3">
    <div className="flex flex-wrap items-center gap-2">
      <h2 className="text-lg font-bold tracking-tight text-navy-900">{title}</h2>
      <span className="rounded-full bg-navy-100 px-2.5 py-0.5 text-[11px] font-semibold text-navy-800">{badge}</span>
    </div>
    <p className="text-xs text-slate-600 leading-relaxed">{children}</p>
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
          {row.AI>0 && <div className="h-full bg-teal-700" style={{width:`${row.AI/row.total*100}%`}} title={`AI: ${fmt(row.AI)}`}/>}
          {row.Human>0 && <div className="h-full bg-blue-600" style={{width:`${row.Human/row.total*100}%`}} title={`Human: ${fmt(row.Human)}`}/>}
        </div>
      </div>
    </div>)}
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600 pt-2">
      <span><span className="inline-block w-2.5 h-2.5 bg-teal-700 mr-1.5"/>AI-labeled</span>
      <span><span className="inline-block w-2.5 h-2.5 bg-blue-600 mr-1.5"/>Human-labeled</span>
    </div>
  </div>;
}

/** One bar per day for the week section (at most 32 days). */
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
          {p.AI>0 && <div className="bg-teal-700" style={{height:`${p.AI/p.total*100}%`}}/>}
        </div>
      </div>)}
    </div>
    <div className="flex gap-3 sm:gap-5 mt-2 px-2">
      {points.map(p=><span key={p.key} className="flex-1 min-w-0 text-center text-[10px] sm:text-xs text-slate-500">{p.key.slice(5)}</span>)}
    </div>
    <p className="text-xs text-slate-500 mt-3">Daily totals respond to all selected filters. Hover over each bar for AI/Human counts.</p>
  </div>;
}

const inputClass = 'mt-2 block w-full h-10 rounded-md border border-slate-300 px-2 text-sm font-normal text-slate-900';
const resetClass = 'inline-flex items-center gap-1.5 h-9 border border-slate-300 rounded-md px-3 text-xs font-semibold text-navy-900 hover:bg-slate-50';
const exportClass = 'inline-flex items-center gap-1.5 h-9 rounded-md bg-navy-900 px-3 text-xs font-semibold text-white hover:bg-navy-800 disabled:opacity-40';

interface CorpusLanguageFilters {from:string;to:string;creatorType:CreatorFilter;lang:string}

/** Full-corpus language section. Loads corpus_language.json itself. */
function CorpusLanguageSection() {
  const [data,setData]=useState<CorpusAggregate<LanguageRow>|null>(null);
  const [error,setError]=useState<string|null>(null);
  const [granularity,setGranularity]=useState<TimeGranularity>('month');
  const [filters,setFilters]=useState<CorpusLanguageFilters>({from:'',to:'',creatorType:'All',lang:'All'});
  useEffect(()=>{
    let active=true;
    loadCorpusLanguage().then(loaded=>{
      if (!active) return;
      setData(loaded);
      setFilters({from:loaded.meta.period_start,to:loaded.meta.period_end,creatorType:'All',lang:'All'});
    }).catch((err:unknown)=>{
      if (active) setError(err instanceof Error ? err.message : 'Unknown error');
    });
    return ()=>{active=false;};
  },[]);
  const filtered=useMemo(()=>data ? filterAggregateRows(data.rows,{from:filters.from,to:filters.to,creatorType:filters.creatorType,lang:filters.lang}):[],[data,filters]);
  const total=useMemo(()=>totalCount(filtered),[filtered]);
  const languageCounts=useMemo(()=>{
    const map=new Map<string,DistributionRow>();
    for (const row of filtered) {
      const item=map.get(row.lang) ?? {key:row.lang,total:0,AI:0,Human:0};
      item.total+=row.count; item[row.creatorType]+=row.count; map.set(row.lang,item);
    }
    return Array.from(map.values()).sort((a,b)=>b.total-a.total||a.key.localeCompare(b.key));
  },[filtered]);
  const languages=useMemo(()=>data ? [...new Set(data.rows.map(r=>r.lang))].sort((a,b)=>formatLanguageLabel(a).localeCompare(formatLanguageLabel(b))):[],[data]);
  const periods=useMemo(()=>bucketByCreator(filtered,granularity,filters.from,filters.to),[filtered,granularity,filters.from,filters.to]);
  const undCount=languageCounts.find(r=>r.key==='und')?.total ?? 0;

  if (error) return <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-sm text-red-700">Unable to load the corpus language summary: {error}</div>;
  if (!data) return <div className="rounded-md border border-slate-200 bg-white p-8 text-sm text-slate-600">Loading the corpus language summary…</div>;
  const {meta}=data;
  const reset=()=>setFilters({from:meta.period_start,to:meta.period_end,creatorType:'All',lang:'All'});

  return <div className="space-y-5">
    <SectionHeading title="Languages" badge={`Full corpus · ${fmt(meta.total_notes)} notes`}>
      Every note in the {meta.snapshot_date} snapshot ({meta.period_start} to {meta.period_end}). Language is machine-detected by three voting detectors (<code>classification/language/</code>). <code>und</code> means the detectors could not agree or the text was too short.
    </SectionHeading>
    <section className="rounded-lg border border-slate-200 bg-white p-5" aria-label="Language filters">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <label className="block text-xs font-semibold text-navy-900">From date
          <input type="date" value={filters.from} min={meta.period_start} max={meta.period_end} onChange={e=>setFilters(f=>({...f,from:e.target.value}))} className={inputClass}/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">To date
          <input type="date" value={filters.to} min={meta.period_start} max={meta.period_end} onChange={e=>setFilters(f=>({...f,to:e.target.value}))} className={inputClass}/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Creator type
          <select value={filters.creatorType} onChange={e=>setFilters(f=>({...f,creatorType:e.target.value as CreatorFilter}))} className={inputClass}>
            <option value="All">All creators</option><option value="AI">AI</option><option value="Human">Human</option>
          </select>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Language
          <select value={filters.lang} onChange={e=>setFilters(f=>({...f,lang:e.target.value}))} className={inputClass}>
            <option value="All">All languages</option>{languages.map(l=><option key={l} value={l}>{formatLanguageLabel(l)}</option>)}
          </select>
        </label>
      </div>
      <div className="mt-4 flex items-center flex-wrap gap-3">
        <button type="button" onClick={reset} className={resetClass}><RefreshCcw className="h-3.5 w-3.5"/> Reset filters</button>
        <button type="button" onClick={()=>exportAggregateCsv(filtered,['date','creatorType','lang','count'],'community_notes_corpus_language_filtered.csv')} disabled={filtered.length===0} className={exportClass}><Download className="h-3.5 w-3.5"/> Export filtered CSV ({fmt(filtered.length)} rows)</button>
        <span className="text-xs text-slate-500">{fmt(total)} of {fmt(meta.total_notes)} notes in active filters</span>
      </div>
      {filters.from>filters.to && <p role="alert" className="text-xs text-red-700 mt-3">The start date must not be after the end date.</p>}
    </section>
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      <StatCard icon={<BarChart3 className="h-4 w-4"/>} label="Notes in selection" value={fmt(total)} note={`${percent(total,meta.total_notes)} of the full corpus`}/>
      <StatCard icon={<Languages className="h-4 w-4"/>} label="Detected languages" value={fmt(languageCounts.length)} note="Language codes in filtered results"/>
      <StatCard icon={<Info className="h-4 w-4"/>} label="Undetermined" value={percent(undCount,total)} note={`${fmt(undCount)} notes labeled 'und'`}/>
    </div>
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
      <div className="xl:col-span-5">
        <Panel title="Notes by Detected Language" subtitle="Top 10 languages in the selection, split by AI and Human.">
          <RankedBars rows={languageCounts.slice(0,10)} titleForKey={formatLanguageLabel} denominator={total} emptyText="No language records match these filters."/>
        </Panel>
      </div>
      <div className="xl:col-span-7">
        <Panel title="Note Creation Over Time" subtitle={`AI and Human notes per ${granularity}, with all language filters applied.`}>
          <PeriodBarChart periods={periods} granularity={granularity} onGranularityChange={setGranularity}/>
        </Panel>
      </div>
    </div>
  </div>;
}

/** July-week topic section. Topics have only been run on this week. Loads week_topics.json itself. */
function WeekTopicSection() {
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
  const topicName=(topic:string)=>summary?.topicNames[topic] ?? prettyTopic(topic);
  const filtered=useMemo(()=>summary ? filterLanguageTopicRows(summary,filters):[],[summary,filters]);
  const totals=useMemo(()=>filtered.reduce((acc,row)=>acc+row.count,0),[filtered]);
  const topicCounts=useMemo(()=>groupCount(filtered,'topic').sort((a,b)=>b.total-a.total||a.key.localeCompare(b.key)),[filtered]);
  const languages=useMemo(()=>summary ? [...new Set(summary.counts.map(row=>row.language))].sort((a,b)=>formatLanguageLabel(a).localeCompare(formatLanguageLabel(b))):[],[summary]);
  const topics=useMemo(()=>summary ? [...new Set(summary.counts.map(row=>row.topic))].sort((a,b)=>(summary.topicNames[a] ?? a).localeCompare(summary.topicNames[b] ?? b)):[],[summary]);
  const reset=()=>summary && setFilters({from:summary.periodStart,to:summary.periodEnd,creatorType:'All',language:'All',topic:'All'});

  if (loading) return <div className="rounded-md border border-slate-200 bg-white p-8 text-sm text-slate-600">Loading the week topic summary…</div>;
  if (!summary || error) return <div role="alert" className="rounded-md border border-red-200 bg-white p-6 text-sm text-red-700">Unable to load the week topic summary: {error}</div>;

  return <div className="space-y-5">
    <SectionHeading title="Topics" badge={`July week only · ${fmt(summary.totalNotes)} notes · provisional`}>
      Topic labels exist only for the Phase 2 week export ({summary.periodStart} to {summary.periodEnd}, active notes). The topic classifier is about 70% accurate and has not passed its quality gate, so treat these charts as exploratory. Do not add these counts to the full-corpus numbers above.
    </SectionHeading>

    <section className="rounded-lg border border-slate-200 bg-white p-5" aria-label="Topic filters">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <label className="block text-xs font-semibold text-navy-900">From date
          <input type="date" value={filters.from} min={summary.periodStart} max={summary.periodEnd} onChange={e=>setFilters(f=>({...f,from:e.target.value}))} className={inputClass}/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">To date
          <input type="date" value={filters.to} min={summary.periodStart} max={summary.periodEnd} onChange={e=>setFilters(f=>({...f,to:e.target.value}))} className={inputClass}/>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Creator type
          <select value={filters.creatorType} onChange={e=>setFilters(f=>({...f,creatorType:e.target.value as LanguageTopicFilters['creatorType']}))} className={inputClass}>
            <option value="All">All creators</option><option value="AI">AI</option><option value="Human">Human</option>
          </select>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Language
          <select value={filters.language} onChange={e=>setFilters(f=>({...f,language:e.target.value}))} className={inputClass}>
            <option value="All">All languages</option>{languages.map(l=><option key={l} value={l}>{formatLanguageLabel(l)}</option>)}
          </select>
        </label>
        <label className="block text-xs font-semibold text-navy-900">Topic (provisional)
          <select value={filters.topic} onChange={e=>setFilters(f=>({...f,topic:e.target.value}))} className={inputClass}>
            <option value="All">All topics</option>{topics.map(t=><option key={t} value={t}>{topicName(t)}</option>)}
          </select>
        </label>
      </div>
      <div className="mt-4 flex items-center flex-wrap gap-3">
        <button type="button" onClick={reset} className={resetClass}><RefreshCcw className="h-3.5 w-3.5"/> Reset filters</button>
        <button type="button" onClick={()=>downloadLanguageTopicCsv(filtered)} disabled={filtered.length===0} className={exportClass}><Download className="h-3.5 w-3.5"/> Export filtered CSV ({fmt(filtered.length)} rows)</button>
        <span className="text-xs text-slate-500">{fmt(totals)} of {fmt(summary.totalNotes)} week notes in active filters</span>
      </div>
      {filters.from>filters.to && <p role="alert" className="text-xs text-red-700 mt-3">The start date must not be after the end date.</p>}
    </section>

    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
      <StatCard icon={<BarChart3 className="h-4 w-4"/>} label="Notes in selection" value={fmt(totals)} note={`${percent(totals,summary.totalNotes)} of the July week`}/>
      <StatCard icon={<Tags className="h-4 w-4"/>} label="Provisional topics" value={fmt(topicCounts.length)} note="Includes 'Unclear' and 'Other' labels"/>
    </div>

    <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
      <Panel title="Notes by Topic" subtitle="Top 10 provisional topic labels in the selection. Exploratory only.">
        <RankedBars rows={topicCounts.slice(0,10)} titleForKey={topicName} denominator={totals} emptyText="No topic records match these filters."/>
      </Panel>
      <Panel title="Daily Note Creation" subtitle="AI versus Human counts by creation date, with all topic filters applied.">
        <DayChart rows={filtered} from={filters.from} to={filters.to}/>
      </Panel>
    </div>
  </div>;
}

export function LanguageTopicPage() {
  return <div className="space-y-8">
    <div className="rounded-md border border-navy-100 bg-navy-50 flex items-start gap-3 px-4 py-3 text-xs leading-relaxed text-navy-900" role="note">
      <Info className="shrink-0 h-4 w-4 mt-0.5 text-navy-700"/>
      <p><strong>Two data sets on this page.</strong> Languages cover the full corpus. Topics cover only the July 14–20, 2026 week, because the topic classifier has only been run there. AI/Human is an enrollment-derived research label. Both sections use aggregate counts, not individual notes.</p>
    </div>
    <CorpusLanguageSection/>
    <WeekTopicSection/>
    <section className="rounded-lg border border-slate-200 bg-white p-5 text-xs leading-relaxed text-slate-600">
      <p className="font-semibold text-navy-900 mb-2">Method and limitations</p>
      <p>Both files are built by <code>local/build_dashboard_data.py</code>. Language labels come from <code>classification/language/</code> and join to notes on note ID plus summary hash. The aggregate files do not contain note text, per-note language reliability, or per-note topic confidence, so no confidence threshold is applied. 'Undetermined' languages and 'Unclear' topics stay visible rather than being silently excluded. Shares describe only the selected data and should not be generalized beyond it.</p>
    </section>
  </div>;
}
