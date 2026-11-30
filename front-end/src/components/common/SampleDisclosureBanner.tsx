import { Info } from 'lucide-react';

interface SampleDisclosureBannerProps {
  totalRecords: number;
  filteredCount: number;
  isFiltered: boolean;
  disclaimer: string;
  heading?: string;
  /** Text after the count when no filter is active, e.g. "sample notes loaded". */
  loadedLabel?: string;
}

export function SampleDisclosureBanner({
  totalRecords,
  filteredCount,
  isFiltered,
  disclaimer,
  heading = 'Limited Public Sample',
  loadedLabel = 'sample notes loaded',
}: SampleDisclosureBannerProps) {
  return (
    <div
      role="note"
      aria-label="Dataset scope disclosure"
      className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 rounded-md border border-navy-100 bg-navy-50 px-4 py-3 text-xs text-navy-900"
    >
      <div className="flex items-start sm:items-center gap-2.5">
        <Info className="h-4 w-4 text-navy-700 shrink-0 mt-0.5 sm:mt-0" />
        <p className="leading-relaxed">
          <span className="font-semibold">{heading}: </span>
          {disclaimer}
        </p>
      </div>
      {totalRecords > 0 && (
        <div className="font-mono text-[11px] font-medium text-navy-800 whitespace-nowrap shrink-0 tabular-nums pl-6 sm:pl-0">
          {isFiltered
            ? `${filteredCount.toLocaleString()} / ${totalRecords.toLocaleString()} notes active`
            : `${totalRecords.toLocaleString()} ${loadedLabel}`}
        </div>
      )}
    </div>
  );
}
