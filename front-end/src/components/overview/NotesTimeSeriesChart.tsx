import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ClassificationFilter,
  TimeGranularity,
  TimeSeriesPoint,
} from '../../types/communityNotes';

interface NotesTimeSeriesChartProps {
  data: TimeSeriesPoint[];
  granularity: TimeGranularity;
  onGranularityChange: (granularity: TimeGranularity) => void;
  activeClassification: ClassificationFilter;
  isLoading: boolean;
}

type SeriesMode = 'all' | 'total' | 'split';

const MARGIN = { top: 20, right: 20, bottom: 38, left: 46 };
const CHART_HEIGHT = 300;

function buildNiceTicks(maxVal: number): number[] {
  if (maxVal <= 0) return [0, 1, 2, 3, 4];
  const roughStep = maxVal / 4;
  const magnitude = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const normalized = roughStep / magnitude;
  let step: number;
  if (normalized <= 1) step = 1 * magnitude;
  else if (normalized <= 2) step = 2 * magnitude;
  else if (normalized <= 5) step = 5 * magnitude;
  else step = 10 * magnitude;

  const top = Math.ceil(maxVal / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= top; v += step) {
    ticks.push(v);
  }
  return ticks;
}

export function NotesTimeSeriesChart({
  data,
  granularity,
  onGranularityChange,
  activeClassification,
  isLoading,
}: NotesTimeSeriesChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState<number>(640);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const [seriesMode, setSeriesMode] = useState<SeriesMode>('all');

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const updateWidth = () => {
      const next = Math.floor(el.getBoundingClientRect().width);
      if (next > 0) setWidth(next);
    };

    updateWidth();
    const observer = new ResizeObserver(updateWidth);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const innerWidth = Math.max(120, width - MARGIN.left - MARGIN.right);
  const innerHeight = CHART_HEIGHT - MARGIN.top - MARGIN.bottom;

  const effectiveMode: SeriesMode =
    activeClassification !== 'ALL' ? 'total' : seriesMode;

  const { yTicks, yMax, coords } = useMemo(() => {
    if (data.length === 0) {
      return { yTicks: [0, 1, 2, 3, 4], yMax: 4, coords: [] };
    }

    const rawMax = data.reduce((acc, d) => {
      if (effectiveMode === 'split') {
        return Math.max(acc, d.potentiallyMisleading, d.notMisleading);
      }
      return Math.max(acc, d.total);
    }, 0);

    const ticks = buildNiceTicks(rawMax);
    const maxTick = ticks[ticks.length - 1] || 4;

    const points = data.map((point, index) => {
      const x =
        data.length === 1
          ? innerWidth / 2
          : (index / (data.length - 1)) * innerWidth;
      const yTotal = innerHeight - (point.total / maxTick) * innerHeight;
      const yMisleading =
        innerHeight - (point.potentiallyMisleading / maxTick) * innerHeight;
      const yNotMisleading =
        innerHeight - (point.notMisleading / maxTick) * innerHeight;

      return {
        ...point,
        x,
        yTotal,
        yMisleading,
        yNotMisleading,
      };
    });

    return { yTicks: ticks, yMax: maxTick, coords: points };
  }, [data, effectiveMode, innerHeight, innerWidth]);

  const toPolyline = (
    selector: (pt: (typeof coords)[number]) => number,
  ): string => {
    return coords.map((pt) => `${pt.x.toFixed(1)},${selector(pt).toFixed(1)}`).join(' ');
  };

  const toAreaPath = (
    selector: (pt: (typeof coords)[number]) => number,
  ): string => {
    if (coords.length === 0) return '';
    const first = coords[0];
    const last = coords[coords.length - 1];
    const linePart = coords
      .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${selector(pt).toFixed(1)}`)
      .join(' ');
    return `${linePart} L ${last.x.toFixed(1)} ${innerHeight} L ${first.x.toFixed(1)} ${innerHeight} Z`;
  };

  const xTickIndices = useMemo(() => {
    if (coords.length <= 1) return coords.map((_, i) => i);
    const maxLabels = width < 480 ? 4 : width < 720 ? 6 : 8;
    if (coords.length <= maxLabels) return coords.map((_, i) => i);
    const step = Math.ceil((coords.length - 1) / (maxLabels - 1));
    const indices: number[] = [];
    for (let i = 0; i < coords.length; i += step) {
      indices.push(i);
    }
    if (indices[indices.length - 1] !== coords.length - 1) {
      indices.push(coords.length - 1);
    }
    return indices;
  }, [coords, width]);

  const handlePointerMove = (e: React.MouseEvent<SVGRectElement>) => {
    if (coords.length === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = e.clientX - rect.left;
    let nearestIdx = 0;
    let minDist = Infinity;
    for (let i = 0; i < coords.length; i++) {
      const dist = Math.abs(coords[i].x - relX);
      if (dist < minDist) {
        minDist = dist;
        nearestIdx = i;
      }
    }
    setHoverIndex(nearestIdx);
  };

  const hoveredPoint = hoverIndex !== null ? coords[hoverIndex] : null;
  const showTotalSeries = effectiveMode === 'all' || effectiveMode === 'total';
  const showSplitSeries = effectiveMode === 'all' || effectiveMode === 'split';

  const totalLineColor =
    activeClassification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING'
      ? '#b45309'
      : activeClassification === 'NOT_MISLEADING'
        ? '#0369a1'
        : '#0f2942';

  const totalSeriesLabel =
    activeClassification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING'
      ? 'Potentially Misleading'
      : activeClassification === 'NOT_MISLEADING'
        ? 'Not Misleading'
        : 'Total Notes';

  return (
    <section
      aria-label="Note creation over time"
      className="rounded-md border border-slate-200 bg-white p-5 flex flex-col"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-slate-100">
        <div>
          <h2 className="text-base font-semibold text-navy-900">
            Note Creation Over Time
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Volume of notes grouped by creation date ({granularity === 'day' ? 'daily' : granularity === 'week' ? 'weekly' : 'monthly'} buckets)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {activeClassification === 'ALL' && (
            <div
              className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5"
              role="group"
              aria-label="Series display"
            >
              {(
                [
                  { id: 'all', label: 'All' },
                  { id: 'total', label: 'Total' },
                  { id: 'split', label: 'By Class' },
                ] as const
              ).map((option) => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => setSeriesMode(option.id)}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors ${
                    seriesMode === option.id
                      ? 'bg-white text-navy-900 shadow-xs'
                      : 'text-slate-600 hover:text-navy-900'
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          )}

          <div
            className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5"
            role="group"
            aria-label="Time granularity"
          >
            {(
              [
                { id: 'day', label: 'Day' },
                { id: 'week', label: 'Week' },
                { id: 'month', label: 'Month' },
              ] as const
            ).map((option) => (
              <button
                key={option.id}
                type="button"
                onClick={() => onGranularityChange(option.id)}
                className={`px-2.5 py-1 text-xs font-medium rounded transition-colors ${
                  granularity === option.id
                    ? 'bg-navy-900 text-white'
                    : 'text-slate-600 hover:text-navy-900'
                }`}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Legend */}
      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600">
        {showTotalSeries && (
          <div className="inline-flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-[2px] inline-block"
              style={{ backgroundColor: totalLineColor }}
            />
            <span className="font-medium text-slate-700">{totalSeriesLabel}</span>
          </div>
        )}
        {showSplitSeries && (
          <>
            <div className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-[2px] bg-amber-700 inline-block" />
              <span>Potentially Misleading</span>
            </div>
            <div className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-[2px] bg-sky-700 inline-block" />
              <span>Not Misleading</span>
            </div>
          </>
        )}
      </div>

      {/* Chart Area */}
      <div ref={containerRef} className="relative mt-3 w-full">
        {isLoading ? (
          <div className="h-[300px] w-full rounded bg-slate-100 animate-pulse" />
        ) : data.length === 0 ? (
          <div className="h-[300px] flex flex-col items-center justify-center text-center px-4">
            <p className="text-sm font-semibold text-slate-700">
              No notes match the active filters
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Adjust the date range or classification filter to view creation trends.
            </p>
          </div>
        ) : (
          <>
            <svg
              width={width}
              height={CHART_HEIGHT}
              role="img"
              aria-label="Line chart showing Community Notes creation over time"
              className="block overflow-visible select-none"
            >
              <g transform={`translate(${MARGIN.left},${MARGIN.top})`}>
                {/* Horizontal gridlines & Y ticks */}
                {yTicks.map((tick) => {
                  const y = innerHeight - (tick / yMax) * innerHeight;
                  return (
                    <g key={tick}>
                      <line
                        x1={0}
                        x2={innerWidth}
                        y1={y}
                        y2={y}
                        stroke="#e2e8f0"
                        strokeDasharray={tick === 0 ? undefined : '3 3'}
                      />
                      <text
                        x={-10}
                        y={y + 4}
                        textAnchor="end"
                        className="fill-slate-500 font-mono text-[11px]"
                      >
                        {tick.toLocaleString()}
                      </text>
                    </g>
                  );
                })}

                {/* Subtle area fill for total series */}
                {showTotalSeries && coords.length > 1 && (
                  <path
                    d={toAreaPath((pt) => pt.yTotal)}
                    fill={totalLineColor}
                    fillOpacity={effectiveMode === 'total' ? 0.08 : 0.04}
                  />
                )}

                {/* Split Classification Lines */}
                {showSplitSeries && coords.length > 1 && (
                  <>
                    <polyline
                      fill="none"
                      stroke="#b45309"
                      strokeWidth={1.75}
                      strokeLinejoin="round"
                      strokeLinecap="round"
                      points={toPolyline((pt) => pt.yMisleading)}
                    />
                    <polyline
                      fill="none"
                      stroke="#0369a1"
                      strokeWidth={1.75}
                      strokeLinejoin="round"
                      strokeLinecap="round"
                      points={toPolyline((pt) => pt.yNotMisleading)}
                    />
                  </>
                )}

                {/* Total Notes Line */}
                {showTotalSeries && coords.length > 1 && (
                  <polyline
                    fill="none"
                    stroke={totalLineColor}
                    strokeWidth={2.25}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={toPolyline((pt) => pt.yTotal)}
                  />
                )}

                {/* Point markers when compact series */}
                {coords.length <= 45 &&
                  coords.map((pt) => (
                    <g key={pt.periodKey}>
                      {showSplitSeries && (
                        <>
                          <circle
                            cx={pt.x}
                            cy={pt.yMisleading}
                            r={2.5}
                            fill="#b45309"
                          />
                          <circle
                            cx={pt.x}
                            cy={pt.yNotMisleading}
                            r={2.5}
                            fill="#0369a1"
                          />
                        </>
                      )}
                      {showTotalSeries && (
                        <circle
                          cx={pt.x}
                          cy={pt.yTotal}
                          r={coords.length === 1 ? 4.5 : 3}
                          fill={totalLineColor}
                        />
                      )}
                    </g>
                  ))}

                {/* X-axis baseline & labels */}
                <line
                  x1={0}
                  x2={innerWidth}
                  y1={innerHeight}
                  y2={innerHeight}
                  stroke="#cbd5e1"
                />
                {xTickIndices.map((idx) => {
                  const pt = coords[idx];
                  if (!pt) return null;
                  return (
                    <g key={pt.periodKey} transform={`translate(${pt.x}, ${innerHeight})`}>
                      <line y1={0} y2={5} stroke="#94a3b8" />
                      <text
                        y={20}
                        textAnchor={
                          idx === 0 && coords.length > 1
                            ? 'start'
                            : idx === coords.length - 1 && coords.length > 1
                              ? 'end'
                              : 'middle'
                        }
                        className="fill-slate-500 font-mono text-[11px]"
                      >
                        {pt.label}
                      </text>
                    </g>
                  );
                })}

                {/* Hover Crosshair & Active Dots */}
                {hoveredPoint && (
                  <g className="pointer-events-none">
                    <line
                      x1={hoveredPoint.x}
                      x2={hoveredPoint.x}
                      y1={0}
                      y2={innerHeight}
                      stroke="#64748b"
                      strokeDasharray="3 3"
                    />
                    {showSplitSeries && (
                      <>
                        <circle
                          cx={hoveredPoint.x}
                          cy={hoveredPoint.yMisleading}
                          r={4.5}
                          fill="#b45309"
                          stroke="#ffffff"
                          strokeWidth={1.5}
                        />
                        <circle
                          cx={hoveredPoint.x}
                          cy={hoveredPoint.yNotMisleading}
                          r={4.5}
                          fill="#0369a1"
                          stroke="#ffffff"
                          strokeWidth={1.5}
                        />
                      </>
                    )}
                    {showTotalSeries && (
                      <circle
                        cx={hoveredPoint.x}
                        cy={hoveredPoint.yTotal}
                        r={5}
                        fill={totalLineColor}
                        stroke="#ffffff"
                        strokeWidth={2}
                      />
                    )}
                  </g>
                )}

                {/* Invisible Pointer Capture Overlay */}
                <rect
                  x={0}
                  y={0}
                  width={innerWidth}
                  height={innerHeight}
                  fill="transparent"
                  onMouseMove={handlePointerMove}
                  onMouseLeave={() => setHoverIndex(null)}
                />
              </g>
            </svg>

            {/* Floating Tooltip */}
            {hoveredPoint && (
              <div
                className="pointer-events-none absolute top-2 z-20 rounded-md border border-slate-200 bg-white px-3 py-2.5 shadow-md text-xs min-w-[175px]"
                style={{
                  left:
                    hoveredPoint.x > innerWidth * 0.6
                      ? Math.max(8, MARGIN.left + hoveredPoint.x - 190)
                      : Math.min(width - 190, MARGIN.left + hoveredPoint.x + 14),
                }}
              >
                <p className="font-mono font-semibold text-navy-900 border-b border-slate-100 pb-1.5 mb-1.5">
                  {hoveredPoint.label}
                  <span className="ml-1.5 font-normal text-slate-400">
                    ({hoveredPoint.periodKey})
                  </span>
                </p>
                <div className="space-y-1 tabular-nums">
                  {showTotalSeries && (
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-slate-600">{totalSeriesLabel}</span>
                      <span className="font-mono font-semibold text-navy-900">
                        {hoveredPoint.total.toLocaleString()}
                      </span>
                    </div>
                  )}
                  {showSplitSeries && (
                    <>
                      <div className="flex items-center justify-between gap-4">
                        <span className="text-amber-800">Potentially Misleading</span>
                        <span className="font-mono font-semibold text-amber-800">
                          {hoveredPoint.potentiallyMisleading.toLocaleString()}
                        </span>
                      </div>
                      <div className="flex items-center justify-between gap-4">
                        <span className="text-sky-800">Not Misleading</span>
                        <span className="font-mono font-semibold text-sky-800">
                          {hoveredPoint.notMisleading.toLocaleString()}
                        </span>
                      </div>
                    </>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
