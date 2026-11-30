import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  Info,
} from 'lucide-react';
import {
  groupAndRankTweets,
  resolveDateWindowRange,
  shiftAnchorDate,
  triggerTopTweetsCsvDownload,
} from '../../services/topTweetsService';
import {
  CommunityNote,
  DatasetBounds,
  DatasetDescriptor,
  TopTweetsTimeWindow,
  TweetNoteSummary,
} from '../../types/communityNotes';
import { TopTweetsBarChart } from './TopTweetsBarChart';
import { TweetNotesDrawer } from './TweetNotesDrawer';

interface TopTweetsPageProps {
  descriptor: DatasetDescriptor;
  bounds: DatasetBounds;
  notes: CommunityNote[];
  isLoading: boolean;
}

export function TopTweetsPage({
  descriptor,
  bounds,
  notes,
  isLoading,
}: TopTweetsPageProps) {
  const [timeWindow, setTimeWindow] = useState<TopTweetsTimeWindow>('all');
  const [anchorDate, setAnchorDate] = useState<string>('');
  const [selectedTweetId, setSelectedTweetId] = useState<string | null>(null);

  useEffect(() => {
    if (bounds.maxDate && !anchorDate) {
      setAnchorDate(bounds.maxDate);
    }
  }, [anchorDate, bounds.maxDate]);

  const resolvedWindow = useMemo(
    () => resolveDateWindowRange(timeWindow, anchorDate, bounds),
    [anchorDate, bounds, timeWindow],
  );

  const { filteredNotesCount, rankedTweets } = useMemo(
    () =>
      groupAndRankTweets(
        notes,
        resolvedWindow.startDate,
        resolvedWindow.endDate,
      ),
    [notes, resolvedWindow.endDate, resolvedWindow.startDate],
  );

  const topTwentyTweets = useMemo(
    () => rankedTweets.slice(0, 20),
    [rankedTweets],
  );

  const selectedTweet: TweetNoteSummary | null = useMemo(() => {
    if (!selectedTweetId) return null;
    return rankedTweets.find((t) => t.tweetId === selectedTweetId) ?? null;
  }, [rankedTweets, selectedTweetId]);

  // Clear drawer selection if the active filter excludes the selected tweet
  useEffect(() => {
    if (selectedTweetId && !selectedTweet) {
      setSelectedTweetId(null);
    }
  }, [selectedTweet, selectedTweetId]);

  const maxNoteCount =
    rankedTweets.length > 0 ? rankedTweets[0].noteCount : 0;

  const stepDays = timeWindow === 'day' ? 1 : 7;

  return (
    <div className="space-y-5">
      {/* Recent-window & Non-Platform-Wide Ranking Disclosure */}
      <div
        role="note"
        aria-label="Recent-notes window and ranking scope disclosure"
        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 rounded-md border border-navy-100 bg-navy-50 px-4 py-3 text-xs text-navy-900"
      >
        <div className="flex items-start sm:items-center gap-2.5">
          <Info className="h-4 w-4 text-navy-700 shrink-0 mt-0.5 sm:mt-0" />
          <p className="leading-relaxed">
            <span className="font-semibold">Recent Notes Ranking Notice: </span>
            These rankings count every Community Note created{' '}
            {bounds.minDate ? `from ${bounds.minDate} to ${bounds.maxDate}` : 'in the recent window'} (
            {bounds.totalRecords > 0
              ? `${bounds.totalRecords.toLocaleString()} notes`
              : `the ${descriptor.title.toLowerCase()}`}
            ). Notes written before that window are not counted, so these are{' '}
            <span className="font-semibold">not all-time or platform-wide X rankings</span>.
          </p>
        </div>
        {bounds.totalRecords > 0 && (
          <div className="font-mono text-[11px] font-medium text-navy-800 whitespace-nowrap shrink-0 tabular-nums pl-6 sm:pl-0">
            {filteredNotesCount.toLocaleString()} / {bounds.totalRecords.toLocaleString()} notes in window
          </div>
        )}
      </div>

      {/* Filter & Export Toolbar */}
      <section
        aria-label="Top Tweets date window and export controls"
        className="rounded-md border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            {/* Day / Week / All Dates Segmented Control */}
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-600 inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5 text-slate-500" />
                Time Window
              </span>
              <div
                className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5"
                role="group"
                aria-label="Date window filter"
              >
                {(
                  [
                    { id: 'day', label: 'Day' },
                    { id: 'week', label: 'Week' },
                    { id: 'all', label: 'All Dates' },
                  ] as const
                ).map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    onClick={() => setTimeWindow(option.id)}
                    className={`px-3 py-1.5 text-xs font-semibold rounded transition-colors ${
                      timeWindow === option.id
                        ? 'bg-navy-900 text-white'
                        : 'text-slate-600 hover:text-navy-900'
                    }`}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Anchor Date Selector for Day / Week */}
            {timeWindow !== 'all' && bounds.minDate && bounds.maxDate && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={anchorDate <= bounds.minDate}
                  onClick={() =>
                    setAnchorDate((curr) =>
                      shiftAnchorDate(curr, -stepDays, bounds),
                    )
                  }
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-600 hover:bg-slate-50 hover:text-navy-900 disabled:opacity-40 disabled:cursor-not-allowed"
                  aria-label={`Previous ${timeWindow}`}
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <input
                  type="date"
                  aria-label={
                    timeWindow === 'day'
                      ? 'Selected day'
                      : 'Week ending date'
                  }
                  value={anchorDate}
                  min={bounds.minDate}
                  max={bounds.maxDate}
                  onChange={(e) => {
                    if (e.target.value) setAnchorDate(e.target.value);
                  }}
                  className="h-8 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-mono text-slate-900 tabular-nums focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
                />
                <button
                  type="button"
                  disabled={anchorDate >= bounds.maxDate}
                  onClick={() =>
                    setAnchorDate((curr) =>
                      shiftAnchorDate(curr, stepDays, bounds),
                    )
                  }
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-600 hover:bg-slate-50 hover:text-navy-900 disabled:opacity-40 disabled:cursor-not-allowed"
                  aria-label={`Next ${timeWindow}`}
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}

            <span className="text-xs text-slate-500 font-mono tabular-nums">
              {timeWindow === 'day'
                ? `Date: ${resolvedWindow.label}`
                : timeWindow === 'week'
                  ? `7-day window: ${resolvedWindow.label}`
                  : `Full recent window: ${resolvedWindow.label}`}
            </span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              disabled={isLoading || rankedTweets.length === 0}
              onClick={() =>
                triggerTopTweetsCsvDownload(
                  rankedTweets,
                  timeWindow,
                  resolvedWindow,
                )
              }
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-navy-900 px-3.5 text-xs font-semibold text-white hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-45 whitespace-nowrap shrink-0 transition-colors"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV ({rankedTweets.length.toLocaleString()} tweets)
            </button>
          </div>
        </div>
      </section>

      {/* Window Summary KPI Strip */}
      <section
        aria-label="Active window tweet summary"
        className="grid grid-cols-1 sm:grid-cols-3 gap-4"
      >
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Notes in Active Window
          </p>
          <p className="mt-2 text-2xl font-bold text-navy-900 tabular-nums">
            {isLoading ? '—' : filteredNotesCount.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Grouped into {isLoading ? '—' : rankedTweets.length.toLocaleString()} unique tweets
          </p>
        </div>

        <div className="rounded-md border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Unique Tweets Receiving Notes
          </p>
          <p className="mt-2 text-2xl font-bold text-navy-900 tabular-nums">
            {isLoading ? '—' : rankedTweets.length.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Showing top {Math.min(20, rankedTweets.length)} ranked in table below
          </p>
        </div>

        <div className="rounded-md border border-slate-200 bg-white p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Highest Note Volume (Single Tweet)
          </p>
          <p className="mt-2 text-2xl font-bold text-navy-900 tabular-nums">
            {isLoading ? '—' : maxNoteCount.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-slate-500 font-mono truncate">
            {rankedTweets.length > 0
              ? `Rank #1: ${rankedTweets[0].tweetId}`
              : 'No tweets in window'}
          </p>
        </div>
      </section>

      {/* Top 10 Horizontal Bar Chart */}
      <TopTweetsBarChart
        tweets={rankedTweets}
        selectedTweetId={selectedTweetId}
        onSelectTweet={(tweet) => setSelectedTweetId(tweet.tweetId)}
        isLoading={isLoading}
      />

      {/* Top 20 Ranked Tweets Table */}
      <section
        aria-label="Top 20 tweets ranked by note count"
        className="rounded-md border border-slate-200 bg-white overflow-hidden"
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-200 px-4 py-3.5 bg-slate-50/70">
          <div>
            <h2 className="text-sm font-semibold text-navy-900">
              Top 20 Tweets Ranked by Note Count
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Click any tweet row to inspect its associated notes and classifications.
            </p>
          </div>
          <span className="text-xs font-mono text-slate-500 tabular-nums">
            {isLoading
              ? 'Loading...'
              : `Top ${topTwentyTweets.length} of ${rankedTweets.length.toLocaleString()} tweets`}
          </span>
        </div>

        {isLoading ? (
          <div className="divide-y divide-slate-100">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div
                key={idx}
                className="grid grid-cols-12 gap-4 px-4 py-3.5 animate-pulse"
              >
                <div className="col-span-1 h-4 bg-slate-200 rounded" />
                <div className="col-span-3 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-200 rounded" />
                <div className="col-span-2 h-4 bg-slate-100 rounded" />
              </div>
            ))}
          </div>
        ) : topTwentyTweets.length === 0 ? (
          <div className="py-14 px-4 text-center">
            <p className="text-sm font-semibold text-slate-800">
              No tweets found in the selected date window
            </p>
            <p className="mt-1 text-xs text-slate-500 max-w-md mx-auto">
              Switch to All Dates or pick another day/week inside {bounds.minDate} to{' '}
              {bounds.maxDate}.
            </p>
            {timeWindow !== 'all' && (
              <button
                type="button"
                onClick={() => setTimeWindow('all')}
                className="mt-4 inline-flex h-9 items-center rounded-md border border-slate-300 bg-white px-3.5 text-xs font-semibold text-navy-900 hover:bg-slate-50"
              >
                Show All Dates
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-600">
                  <th scope="col" className="w-[72px] px-4 py-3">
                    Rank
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Tweet ID
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Total Notes
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Potentially Misleading
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    Not Misleading
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Note Date Span
                  </th>
                  <th scope="col" className="w-[120px] px-4 py-3 text-right">
                    <span className="sr-only">Inspect Notes</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {topTwentyTweets.map((tweet) => {
                  const isSelected = selectedTweetId === tweet.tweetId;
                  const dateSpan =
                    tweet.earliestNoteDate === tweet.latestNoteDate
                      ? tweet.earliestNoteDate
                      : `${tweet.earliestNoteDate} – ${tweet.latestNoteDate}`;

                  return (
                    <tr
                      key={tweet.tweetId}
                      onClick={() => setSelectedTweetId(tweet.tweetId)}
                      className={`group cursor-pointer transition-colors ${
                        isSelected ? 'bg-navy-50' : 'hover:bg-navy-50/50'
                      }`}
                    >
                      <td className="px-4 py-3 font-mono font-semibold text-navy-900 tabular-nums whitespace-nowrap">
                        #{tweet.rank}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-slate-900 whitespace-nowrap">
                        {tweet.tweetId}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-sm font-bold text-navy-900 tabular-nums whitespace-nowrap">
                        {tweet.noteCount}
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums whitespace-nowrap">
                        <span className="inline-flex items-center justify-end gap-1.5 text-amber-800 font-medium">
                          <AlertTriangle className="h-3.5 w-3.5 text-amber-700 shrink-0" />
                          {tweet.potentiallyMisleadingCount}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right font-mono tabular-nums whitespace-nowrap">
                        <span className="inline-flex items-center justify-end gap-1.5 text-sky-800 font-medium">
                          <CheckCircle2 className="h-3.5 w-3.5 text-sky-700 shrink-0" />
                          {tweet.notMisleadingCount}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-slate-600 tabular-nums whitespace-nowrap">
                        {dateSpan}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedTweetId(tweet.tweetId);
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 group-hover:border-navy-700/30 group-hover:text-navy-900"
                        >
                          <Eye className="h-3 w-3" />
                          View Notes
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <TweetNotesDrawer
        tweet={selectedTweet}
        windowLabel={resolvedWindow.label}
        onClose={() => setSelectedTweetId(null)}
      />
    </div>
  );
}
