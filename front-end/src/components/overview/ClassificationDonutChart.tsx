import { useState } from 'react';
import {
  ClassificationBreakdownItem,
  ClassificationFilter,
  NoteClassification,
} from '../../types/communityNotes';

interface ClassificationDonutChartProps {
  breakdown: ClassificationBreakdownItem[];
  totalNotes: number;
  activeClassification: ClassificationFilter;
  onSelectClassification: (classification: ClassificationFilter) => void;
  isLoading: boolean;
}

const SLICE_COLORS: Record<NoteClassification, string> = {
  MISINFORMED_OR_POTENTIALLY_MISLEADING: '#b45309',
  NOT_MISLEADING: '#0369a1',
};

export function ClassificationDonutChart({
  breakdown,
  totalNotes,
  activeClassification,
  onSelectClassification,
  isLoading,
}: ClassificationDonutChartProps) {
  const [hovered, setHovered] = useState<NoteClassification | null>(null);

  const size = 216;
  const center = size / 2;
  const radius = 78;
  const strokeWidth = 28;
  const circumference = 2 * Math.PI * radius;

  const hoveredItem = hovered
    ? breakdown.find((item) => item.classification === hovered) ?? null
    : null;

  let cumulativeOffset = 0;

  return (
    <section
      aria-label="Note classification distribution"
      className="rounded-md border border-slate-200 bg-white p-5 flex flex-col"
    >
      <div className="pb-4 border-b border-slate-100">
        <h2 className="text-base font-semibold text-navy-900">
          Note Classifications
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Share by assigned classification (click segment to filter)
        </p>
      </div>

      {isLoading ? (
        <div className="flex-1 flex flex-col items-center justify-center py-8 gap-4">
          <div className="h-44 w-44 rounded-full border-[24px] border-slate-100 animate-pulse" />
          <div className="w-full space-y-2">
            <div className="h-9 bg-slate-100 rounded animate-pulse" />
            <div className="h-9 bg-slate-100 rounded animate-pulse" />
          </div>
        </div>
      ) : totalNotes === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center py-12 text-center">
          <p className="text-sm font-semibold text-slate-700">
            No classifications to display
          </p>
          <p className="mt-1 text-xs text-slate-500">
            No notes exist within the selected date range.
          </p>
        </div>
      ) : (
        <div className="flex-1 flex flex-col justify-between pt-5">
          {/* Donut SVG */}
          <div className="relative flex items-center justify-center">
            <svg
              width={size}
              height={size}
              viewBox={`0 0 ${size} ${size}`}
              role="img"
              aria-label="Donut chart of Community Notes classifications"
              className="overflow-visible"
            >
              {/* Base Track */}
              <circle
                cx={center}
                cy={center}
                r={radius}
                fill="none"
                stroke="#f1f5f9"
                strokeWidth={strokeWidth}
              />

              {/* Slices rotated -90deg so 12 o'clock is start */}
              <g transform={`rotate(-90 ${center} ${center})`}>
                {breakdown.map((item) => {
                  if (item.count === 0) return null;
                  const fraction = item.count / totalNotes;
                  const dashLength = fraction * circumference;
                  const gapOffset = -cumulativeOffset;
                  cumulativeOffset += dashLength;

                  const isHovered = hovered === item.classification;
                  const isDimmed =
                    (hovered !== null && !isHovered) ||
                    (activeClassification !== 'ALL' &&
                      activeClassification !== item.classification);

                  return (
                    <circle
                      key={item.classification}
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="none"
                      stroke={SLICE_COLORS[item.classification]}
                      strokeWidth={isHovered ? strokeWidth + 4 : strokeWidth}
                      strokeDasharray={`${dashLength} ${circumference}`}
                      strokeDashoffset={gapOffset}
                      opacity={isDimmed ? 0.35 : 1}
                      className="cursor-pointer transition-all duration-150"
                      onMouseEnter={() => setHovered(item.classification)}
                      onMouseLeave={() => setHovered(null)}
                      onClick={() => onSelectClassification(item.classification)}
                    />
                  );
                })}
              </g>
            </svg>

            {/* Center Readout */}
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center px-6">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                {hoveredItem ? hoveredItem.shortLabel : 'Filtered Notes'}
              </span>
              <span className="mt-0.5 text-2xl font-bold text-navy-900 tabular-nums">
                {hoveredItem
                  ? hoveredItem.count.toLocaleString()
                  : totalNotes.toLocaleString()}
              </span>
              <span className="text-xs font-mono text-slate-500 tabular-nums">
                {hoveredItem
                  ? `${hoveredItem.percentage.toFixed(1)}%`
                  : '100.0%'}
              </span>
            </div>
          </div>

          {/* Interactive Legend Rows */}
          <div className="mt-5 space-y-2">
            {breakdown.map((item) => {
              const isSelected = activeClassification === item.classification;
              return (
                <button
                  key={item.classification}
                  type="button"
                  onMouseEnter={() => setHovered(item.classification)}
                  onMouseLeave={() => setHovered(null)}
                  onClick={() => onSelectClassification(item.classification)}
                  className={`w-full flex items-center justify-between gap-3 rounded-md border px-3 py-2.5 text-left transition-colors ${
                    isSelected
                      ? 'border-navy-700 bg-navy-50'
                      : 'border-slate-200 bg-white hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="h-3 w-3 rounded-[2px] shrink-0"
                      style={{ backgroundColor: SLICE_COLORS[item.classification] }}
                    />
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-800 truncate">
                        {item.label}
                      </p>
                      <p className="font-mono text-[11px] text-slate-400 truncate">
                        {item.classification}
                      </p>
                    </div>
                  </div>
                  <div className="text-right shrink-0 tabular-nums">
                    <p className="text-sm font-mono font-semibold text-navy-900">
                      {item.count.toLocaleString()}
                    </p>
                    <p className="text-xs font-mono text-slate-500">
                      {item.percentage.toFixed(1)}%
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
