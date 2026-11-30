import {
  Bot,
  CheckCircle2,
  Clock,
  FileText,
} from 'lucide-react';
import { CorpusMetrics } from '../../services/corpusAggregateService';

interface KpiCardsProps {
  metrics: CorpusMetrics;
  totalCorpusCount: number;
  isLoading: boolean;
}

export function KpiCards({
  metrics,
  totalCorpusCount,
  isLoading,
}: KpiCardsProps) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="rounded-md border border-slate-200 bg-white p-5 animate-pulse"
          >
            <div className="h-3.5 w-28 bg-slate-200 rounded" />
            <div className="mt-3 h-8 w-20 bg-slate-200 rounded" />
            <div className="mt-2.5 h-3 w-36 bg-slate-100 rounded" />
          </div>
        ))}
      </div>
    );
  }

  const shareOfCorpus =
    totalCorpusCount > 0
      ? ((metrics.totalNotes / totalCorpusCount) * 100).toFixed(1)
      : '0.0';

  const cards = [
    {
      label: 'Total Notes',
      value: metrics.totalNotes.toLocaleString(),
      subtext:
        metrics.totalNotes === totalCorpusCount
          ? 'Every note in the corpus'
          : `${shareOfCorpus}% of ${totalCorpusCount.toLocaleString()} corpus notes`,
      icon: FileText,
      iconColor: 'text-navy-800',
    },
    {
      label: 'AI-Written Share',
      value: `${metrics.aiPct.toFixed(1)}%`,
      subtext: `${metrics.aiCount.toLocaleString()} AI · ${metrics.humanCount.toLocaleString()} Human`,
      icon: Bot,
      iconColor: 'text-teal-700',
    },
    {
      label: 'Currently Rated Helpful',
      value: `${metrics.helpfulPct.toFixed(1)}%`,
      subtext: `${metrics.helpfulCount.toLocaleString()} notes in the active view`,
      icon: CheckCircle2,
      iconColor: 'text-sky-700',
    },
    {
      label: 'Needs More Ratings',
      value: `${metrics.needsMoreRatingsPct.toFixed(1)}%`,
      subtext: `${metrics.needsMoreRatingsCount.toLocaleString()} notes still waiting on raters`,
      icon: Clock,
      iconColor: 'text-amber-700',
    },
  ];

  return (
    <section
      aria-label="Key Community Notes metrics"
      className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
    >
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.label}
            className="rounded-md border border-slate-200 bg-white p-5 flex flex-col justify-between"
          >
            <div className="flex items-start justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {card.label}
              </p>
              <Icon className={`h-4 w-4 shrink-0 ${card.iconColor}`} />
            </div>
            <p className="mt-3 text-3xl font-bold tracking-tight text-navy-900 tabular-nums">
              {card.value}
            </p>
            <p className="mt-1.5 text-xs text-slate-500 tabular-nums">
              {card.subtext}
            </p>
          </div>
        );
      })}
    </section>
  );
}
