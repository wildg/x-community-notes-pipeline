import {
  CommunityNote,
  DatasetBounds,
  TopTweetsTimeWindow,
  TweetNoteSummary,
} from '../types/communityNotes';

export interface ResolvedDateWindow {
  startDate: string;
  endDate: string;
  label: string;
}

function addUtcDays(dateStr: string, deltaDays: number): string {
  const [year, month, day] = dateStr.split('-').map(Number);
  const utc = new Date(Date.UTC(year, month - 1, day));
  utc.setUTCDate(utc.getUTCDate() + deltaDays);
  return utc.toISOString().slice(0, 10);
}

export function clampDateToBounds(
  dateStr: string,
  bounds: DatasetBounds,
): string {
  if (!bounds.minDate || !bounds.maxDate) return dateStr;
  if (!dateStr || dateStr < bounds.minDate) return bounds.minDate;
  if (dateStr > bounds.maxDate) return bounds.maxDate;
  return dateStr;
}

export function shiftAnchorDate(
  anchorDate: string,
  deltaDays: number,
  bounds: DatasetBounds,
): string {
  if (!anchorDate) return bounds.maxDate;
  const shifted = addUtcDays(anchorDate, deltaDays);
  return clampDateToBounds(shifted, bounds);
}

export function resolveDateWindowRange(
  mode: TopTweetsTimeWindow,
  anchorDate: string,
  bounds: DatasetBounds,
): ResolvedDateWindow {
  if (!bounds.minDate || !bounds.maxDate) {
    return { startDate: '', endDate: '', label: 'No dates available' };
  }

  if (mode === 'all') {
    return {
      startDate: bounds.minDate,
      endDate: bounds.maxDate,
      label: `${bounds.minDate} to ${bounds.maxDate}`,
    };
  }

  const clampedEnd = clampDateToBounds(anchorDate || bounds.maxDate, bounds);

  if (mode === 'day') {
    return {
      startDate: clampedEnd,
      endDate: clampedEnd,
      label: clampedEnd,
    };
  }

  // 7-day rolling window ending on anchor date
  const rawStart = addUtcDays(clampedEnd, -6);
  const startDate = rawStart < bounds.minDate ? bounds.minDate : rawStart;
  return {
    startDate,
    endDate: clampedEnd,
    label: `${startDate} to ${clampedEnd}`,
  };
}

export interface GroupedTweetsResult {
  filteredNotesCount: number;
  rankedTweets: TweetNoteSummary[];
}

export function groupAndRankTweets(
  notes: CommunityNote[],
  startDate: string,
  endDate: string,
): GroupedTweetsResult {
  if (notes.length === 0) {
    return { filteredNotesCount: 0, rankedTweets: [] };
  }

  const filteredNotes = notes.filter((note) => {
    if (startDate && note.date < startDate) return false;
    if (endDate && note.date > endDate) return false;
    return true;
  });

  const groups = new Map<
    string,
    {
      notes: CommunityNote[];
      potentiallyMisleadingCount: number;
      notMisleadingCount: number;
      earliestNoteDate: string;
      latestNoteDate: string;
      latestTimestampMs: number;
    }
  >();

  for (const note of filteredNotes) {
    let group = groups.get(note.tweetId);
    if (!group) {
      group = {
        notes: [note],
        potentiallyMisleadingCount:
          note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING' ? 1 : 0,
        notMisleadingCount: note.classification === 'NOT_MISLEADING' ? 1 : 0,
        earliestNoteDate: note.date,
        latestNoteDate: note.date,
        latestTimestampMs: note.timestampMs,
      };
      groups.set(note.tweetId, group);
    } else {
      group.notes.push(note);
      if (note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING') {
        group.potentiallyMisleadingCount += 1;
      } else if (note.classification === 'NOT_MISLEADING') {
        group.notMisleadingCount += 1;
      }
      if (note.date < group.earliestNoteDate) {
        group.earliestNoteDate = note.date;
      }
      if (note.date > group.latestNoteDate) {
        group.latestNoteDate = note.date;
      }
      if (note.timestampMs > group.latestTimestampMs) {
        group.latestTimestampMs = note.timestampMs;
      }
    }
  }

  const unsorted = Array.from(groups.entries()).map(([tweetId, group]) => ({
    tweetId,
    noteCount: group.notes.length,
    potentiallyMisleadingCount: group.potentiallyMisleadingCount,
    notMisleadingCount: group.notMisleadingCount,
    earliestNoteDate: group.earliestNoteDate,
    latestNoteDate: group.latestNoteDate,
    latestTimestampMs: group.latestTimestampMs,
    notes: [...group.notes].sort((a, b) => b.timestampMs - a.timestampMs),
  }));

  unsorted.sort((a, b) => {
    if (b.noteCount !== a.noteCount) {
      return b.noteCount - a.noteCount;
    }
    if (b.latestTimestampMs !== a.latestTimestampMs) {
      return b.latestTimestampMs - a.latestTimestampMs;
    }
    return a.tweetId.localeCompare(b.tweetId);
  });

  const rankedTweets: TweetNoteSummary[] = unsorted.map((item, idx) => ({
    rank: idx + 1,
    ...item,
  }));

  return {
    filteredNotesCount: filteredNotes.length,
    rankedTweets,
  };
}

function escapeCsvCell(value: string | number): string {
  const str = String(value);
  if (/[",\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildTopTweetsCsv(
  rankedTweets: TweetNoteSummary[],
  mode: TopTweetsTimeWindow,
  window: ResolvedDateWindow,
): string {
  const headers = [
    'rank',
    'tweetId',
    'noteCount',
    'potentiallyMisleadingCount',
    'notMisleadingCount',
    'earliestNoteDate',
    'latestNoteDate',
    'dateFilterMode',
    'windowStart',
    'windowEnd',
  ];

  const rows = rankedTweets.map((tweet) =>
    [
      escapeCsvCell(tweet.rank),
      escapeCsvCell(tweet.tweetId),
      escapeCsvCell(tweet.noteCount),
      escapeCsvCell(tweet.potentiallyMisleadingCount),
      escapeCsvCell(tweet.notMisleadingCount),
      escapeCsvCell(tweet.earliestNoteDate),
      escapeCsvCell(tweet.latestNoteDate),
      escapeCsvCell(mode),
      escapeCsvCell(window.startDate),
      escapeCsvCell(window.endDate),
    ].join(','),
  );

  return `\uFEFF${[headers.join(','), ...rows].join('\n')}`;
}

export function triggerTopTweetsCsvDownload(
  rankedTweets: TweetNoteSummary[],
  mode: TopTweetsTimeWindow,
  window: ResolvedDateWindow,
): void {
  const csvContent = buildTopTweetsCsv(rankedTweets, mode, window);
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  const windowSlug =
    mode === 'day'
      ? window.startDate
      : `${window.startDate}_to_${window.endDate}`;
  link.href = url;
  link.download = `top_tweets_${mode}_${windowSlug}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
