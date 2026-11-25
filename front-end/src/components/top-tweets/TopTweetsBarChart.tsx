import { useEffect, useMemo, useRef, useState } from 'react';
import { TweetNoteSummary } from '../../types/communityNotes';

interface TopTweetsBarChartProps {
  tweets: TweetNoteSummary[];
  selectedTweetId: string | null;
  onSelectTweet: (tweet: TweetNoteSummary) => void;
  isLoading: boolean;
}

const ROW_HEIGHT = 34;
const BAR_HEIGHT = 20;
const MARGIN = { top: 10, right: 44, bottom: 28, left: 196 };

function buildIntegerTicks(maxVal: number): number[] {
  const safeMax = Math.max(1, maxVal);
  if (safeMax <= 6) {
    return Array.from({ length: safeMax + 1 }, (_, i) => i);
  }
  const step = Math.ceil(safeMax / 5);
  const top = Math.ceil(safeMax / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= top; v += step) {
    ticks.push(v);
  }
  return ticks;
}

export function TopTweetsBarChart({
  tweets,
  selectedTweetId,
  onSelectTweet,
  isLoading,
}: TopTweetsBarChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState<number>(720);
  const [hoveredTweetId, setHoveredTweetId] = useState<string | null>(null);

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

  const topTen = useMemo(() => tweets.slice(0, 10), [tweets]);

  const effectiveLeftMargin = width < 520 ? 132 : MARGIN.left;
  const innerWidth = Math.max(120, width - effectiveLeftMargin - MARGIN.right);
  const innerHeight = Math.max(ROW_HEIGHT, topTen.length * ROW_HEIGHT);
  const svgHeight = innerHeight + MARGIN.top + MARGIN.bottom;

  const { xTicks, xMax } = useMemo(() => {
    const maxCount = topTen.reduce((acc, item) => Math.max(acc, item.noteCount), 0);
    const ticks = buildIntegerTicks(maxCount);
    return {
      xTicks: ticks,
      xMax: ticks[ticks.length - 1] || 1,
    };
  }, [topTen]);

  const hoveredTweet = hoveredTweetId
    ? topTen.find((t) => t.tweetId === hoveredTweetId) ?? null
    : null;

  const formatAxisTweetLabel = (tweet: TweetNoteSummary) => {
    if (width < 520) {
      return `#${tweet.rank} · …${tweet.tweetId.slice(-8)}`;
    }
    return `#${tweet.rank} · ${tweet.tweetId}`;
  };

  return (
    <section
      aria-label="Top 10 tweets by note volume"
      className="rounded-md border border-slate-200 bg-white p-5"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-4 border-b border-slate-100">
        <div>
          <h2 className="text-base font-semibold text-navy-900">
            Top 10 Tweets by Note Volume
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Sample note counts per tweet in the selected date window (click any bar to inspect notes)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
          <div className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-[2px] bg-amber-700 inline-block" />
            <span>Potentially Misleading</span>
          </div>
          <div className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-[2px] bg-sky-700 inline-block" />
            <span>Not Misleading</span>
          </div>
        </div>
      </div>

      <div ref={containerRef} className="relative mt-4 w-full">
        {isLoading ? (
          <div className="space-y-3 py-2">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div
                key={idx}
                className="h-6 rounded bg-slate-100 animate-pulse"
                style={{ width: `${90 - idx * 10}%` }}
              />
            ))}
          </div>
        ) : topTen.length === 0 ? (
          <div className="py-12 text-center">
            <p className="text-sm font-semibold text-slate-700">
              No tweets received notes in this date window
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Select another date or switch to Week / All Dates to inspect rankings.
            </p>
          </div>
        ) : (
          <>
            <svg
              width={width}
              height={svgHeight}
              role="img"
              aria-label="Horizontal bar chart of top 10 tweets by Community Note count"
              className="block overflow-visible select-none"
            >
              <g transform={`translate(${effectiveLeftMargin}, ${MARGIN.top})`}>
                {/* Vertical Gridlines & X-Axis Ticks */}
                {xTicks.map((tick) => {
                  const x = (tick / xMax) * innerWidth;
                  return (
                    <g key={tick}>
                      <line
                        x1={x}
                        x2={x}
                        y1={0}
                        y2={innerHeight}
                        stroke={tick === 0 ? '#cbd5e1' : '#e2e8f0'}
                        strokeDasharray={tick === 0 ? undefined : '3 3'}
                      />
                      <text
                        x={x}
                        y={innerHeight + 18}
                        textAnchor="middle"
                        className="fill-slate-500 font-mono text-[11px]"
                      >
                        {tick}
                      </text>
                    </g>
                  );
                })}

                {/* Bars */}
                {topTen.map((tweet, index) => {
                  const yCenter = index * ROW_HEIGHT + ROW_HEIGHT / 2;
                  const yBar = yCenter - BAR_HEIGHT / 2;
                  const totalWidth = (tweet.noteCount / xMax) * innerWidth;
                  const misleadingWidth =
                    (tweet.potentiallyMisleadingCount / xMax) * innerWidth;
                  const notMisleadingWidth =
                    (tweet.notMisleadingCount / xMax) * innerWidth;

                  const isSelected = selectedTweetId === tweet.tweetId;
                  const isHovered = hoveredTweetId === tweet.tweetId;
                  const isDimmed =
                    hoveredTweetId !== null && hoveredTweetId !== tweet.tweetId;

                  return (
                    <g
                      key={tweet.tweetId}
                      className="cursor-pointer"
                      onMouseEnter={() => setHoveredTweetId(tweet.tweetId)}
                      onMouseLeave={() => setHoveredTweetId(null)}
                      onClick={() => onSelectTweet(tweet)}
                    >
                      {/* Row highlight band */}
                      <rect
                        x={-effectiveLeftMargin}
                        y={index * ROW_HEIGHT}
                        width={width}
                        height={ROW_HEIGHT}
                        rx={3}
                        fill={
                          isSelected
                            ? '#e6eef7'
                            : isHovered
                              ? '#f8fafc'
                              : 'transparent'
                        }
                      />

                      {/* Y-Axis Label */}
                      <text
                        x={-10}
                        y={yCenter + 4}
                        textAnchor="end"
                        className={`font-mono text-[11px] ${
                          isSelected || isHovered
                            ? 'fill-navy-900 font-semibold'
                            : 'fill-slate-600'
                        }`}
                      >
                        {formatAxisTweetLabel(tweet)}
                      </text>

                      {/* Potentially Misleading Segment */}
                      {misleadingWidth > 0 && (
                        <rect
                          x={0}
                          y={yBar}
                          width={misleadingWidth}
                          height={BAR_HEIGHT}
                          fill="#b45309"
                          opacity={isDimmed ? 0.45 : 1}
                          rx={notMisleadingWidth === 0 ? 2 : 0}
                        />
                      )}

                      {/* Not Misleading Segment */}
                      {notMisleadingWidth > 0 && (
                        <rect
                          x={misleadingWidth}
                          y={yBar}
                          width={notMisleadingWidth}
                          height={BAR_HEIGHT}
                          fill="#0369a1"
                          opacity={isDimmed ? 0.45 : 1}
                          rx={2}
                        />
                      )}

                      {/* Value Label at End of Bar */}
                      <text
                        x={totalWidth + 8}
                        y={yCenter + 4}
                        className="fill-navy-900 font-mono text-[11px] font-semibold tabular-nums"
                      >
                        {tweet.noteCount}
                      </text>
                    </g>
                  );
                })}

                {/* X-Axis Baseline */}
                <line
                  x1={0}
                  x2={innerWidth}
                  y1={innerHeight}
                  y2={innerHeight}
                  stroke="#cbd5e1"
                />
              </g>
            </svg>

            {/* Interactive Hover Summary Strip */}
            <div className="mt-2 min-h-[28px] flex items-center justify-between border-t border-slate-100 pt-2 text-xs text-slate-600">
              {hoveredTweet ? (
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 tabular-nums">
                  <span className="font-mono font-semibold text-navy-900">
                    Rank #{hoveredTweet.rank} · Tweet {hoveredTweet.tweetId}
                  </span>
                  <span>
                    Total: <strong className="font-mono text-navy-900">{hoveredTweet.noteCount}</strong>
                  </span>
                  <span className="text-amber-800">
                    Potentially Misleading:{' '}
                    <strong className="font-mono">{hoveredTweet.potentiallyMisleadingCount}</strong>
                  </span>
                  <span className="text-sky-800">
                    Not Misleading:{' '}
                    <strong className="font-mono">{hoveredTweet.notMisleadingCount}</strong>
                  </span>
                </div>
              ) : (
                <span className="text-slate-400">
                  Hover a bar for classification counts or click to inspect associated notes.
                </span>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}
