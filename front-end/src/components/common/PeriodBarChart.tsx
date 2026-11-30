import { CreatorPeriod } from '../../services/corpusAggregateService';
import { TimeGranularity } from '../../types/communityNotes';

interface PeriodBarChartProps {
  periods: CreatorPeriod[];
  granularity: TimeGranularity;
  onGranularityChange: (granularity: TimeGranularity) => void;
  options?: TimeGranularity[];
}

const formatCount = (value: number) => value.toLocaleString('en-CA');
const GRANULARITY_LABELS: Record<TimeGranularity, string> = { day: 'Day', week: 'Week', month: 'Month' };

/** Stacked AI/Human bars per period, drawn with divs. Labels thin out when there are many bars. */
export function PeriodBarChart({
  periods,
  granularity,
  onGranularityChange,
  options = ['week', 'month'],
}: PeriodBarChartProps) {
  const max = Math.max(1, ...periods.map((p) => p.total));
  const labelEvery = Math.max(1, Math.ceil(periods.length / 12));
  const showValues = periods.length <= 16;

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-4 text-xs text-slate-600">
          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 bg-teal-700" />AI</span>
          <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 bg-blue-600" />Human</span>
        </div>
        <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5" role="group" aria-label="Bar period">
          {options.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => onGranularityChange(option)}
              className={`px-2.5 py-1 text-xs font-semibold rounded transition-colors ${
                granularity === option ? 'bg-navy-900 text-white' : 'text-slate-600 hover:text-navy-900'
              }`}
            >
              {GRANULARITY_LABELS[option]}
            </button>
          ))}
        </div>
      </div>
      {periods.length === 0 ? (
        <p className="mt-6 text-sm text-slate-500">Choose a valid date range.</p>
      ) : (
        <>
          <div
            className={`mt-6 flex h-[270px] items-end border-b border-slate-200 pb-1 ${periods.length > 40 ? 'gap-px' : 'gap-1 sm:gap-2'}`}
          >
            {periods.map((p) => (
              <div key={p.periodKey} className="flex h-full flex-1 min-w-0 flex-col items-center justify-end gap-1">
                {showValues && (
                  <span className="text-[10px] font-medium tabular-nums text-slate-700">{formatCount(p.total)}</span>
                )}
                <div
                  role="img"
                  aria-label={`${p.label}: ${formatCount(p.AI)} AI notes and ${formatCount(p.Human)} Human notes`}
                  title={`${p.label}: ${formatCount(p.total)} notes (AI ${formatCount(p.AI)}; Human ${formatCount(p.Human)})`}
                  className="w-full max-w-20 flex flex-col-reverse overflow-hidden rounded-t-sm bg-slate-100"
                  style={{ height: `${p.total > 0 ? Math.max(2, (p.total / max) * 230) : 0}px` }}
                >
                  {p.Human > 0 && <div className="bg-blue-600 w-full" style={{ height: `${(p.Human / p.total) * 100}%` }} />}
                  {p.AI > 0 && <div className="bg-teal-700 w-full" style={{ height: `${(p.AI / p.total) * 100}%` }} />}
                </div>
              </div>
            ))}
          </div>
          <div className={`mt-1.5 flex ${periods.length > 40 ? 'gap-px' : 'gap-1 sm:gap-2'}`}>
            {periods.map((p, i) => (
              <span key={p.periodKey} className="flex-1 min-w-0 overflow-visible whitespace-nowrap text-center text-[10px] text-slate-500">
                {i % labelEvery === 0 ? p.label : ''}
              </span>
            ))}
          </div>
        </>
      )}
      <p className="mt-3 text-xs text-slate-500">Hover over a bar to see its AI and Human counts. Bars reflect active filters.</p>
    </>
  );
}
