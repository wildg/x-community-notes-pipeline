import { TimeGranularity } from '../types/communityNotes';

const MONTH_NAMES = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

/** Monday (UTC) of the ISO week containing a YYYY-MM-DD date. */
export function getIsoWeekStart(dateStr: string): string {
  const [year, month, day] = dateStr.split('-').map(Number);
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  const dayOfWeek = utcDate.getUTCDay(); // 0 = Sun, 1 = Mon...
  const diffToMonday = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
  utcDate.setUTCDate(utcDate.getUTCDate() + diffToMonday);
  return utcDate.toISOString().slice(0, 10);
}

/** Bucket key for a YYYY-MM-DD date: the date, its ISO week start, or YYYY-MM. */
export function periodKeyFor(dateStr: string, granularity: TimeGranularity): string {
  if (granularity === 'month') return dateStr.slice(0, 7);
  if (granularity === 'week') return getIsoWeekStart(dateStr);
  return dateStr;
}

export function formatPeriodLabel(periodKey: string, granularity: TimeGranularity): string {
  if (granularity === 'month') {
    const [year, month] = periodKey.split('-').map(Number);
    return `${MONTH_NAMES[(month - 1) % 12]} ${year}`;
  }
  const [year, month, day] = periodKey.split('-').map(Number);
  const label = `${MONTH_NAMES[(month - 1) % 12]} ${day}`;
  return granularity === 'week' ? `Wk ${label}, ${year.toString().slice(2)}` : `${label}, ${year.toString().slice(2)}`;
}
