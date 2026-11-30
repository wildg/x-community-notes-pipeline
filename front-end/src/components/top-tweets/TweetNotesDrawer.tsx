import { useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  X,
} from 'lucide-react';
import { formatUtcTimestamp } from '../../services/notesDataService';
import { formatClassificationLabel } from '../../services/labels';
import { TweetNoteSummary } from '../../types/communityNotes';

interface TweetNotesDrawerProps {
  tweet: TweetNoteSummary | null;
  windowLabel: string;
  onClose: () => void;
}

export function TweetNotesDrawer({
  tweet,
  windowLabel,
  onClose,
}: TweetNotesDrawerProps) {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  if (!tweet) return null;

  const handleCopy = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 1500);
    } catch {
      // Clipboard API may be unavailable in restricted contexts
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={`Notes associated with tweet ${tweet.tweetId}`}
    >
      <div
        className="fixed inset-0 bg-slate-900/35 backdrop-blur-[1px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 flex h-full w-full max-w-2xl flex-col bg-white border-l border-slate-200 shadow-xl">
        {/* Drawer Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Tweet Note Inspection · Rank #{tweet.rank}
            </p>
            <div className="mt-1 flex items-center gap-2">
              <h3 className="font-mono text-sm font-semibold text-navy-900 truncate">
                Tweet {tweet.tweetId}
              </h3>
              <button
                type="button"
                onClick={() => void handleCopy('tweetId', tweet.tweetId)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-800 shrink-0"
                aria-label="Copy tweet ID"
              >
                {copiedKey === 'tweetId' ? (
                  <Check className="h-3.5 w-3.5 text-emerald-700" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Active date window: <span className="font-mono">{windowLabel}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
            aria-label="Close tweet notes drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Summary Strip */}
        <div className="grid grid-cols-3 divide-x divide-slate-200 border-b border-slate-200 bg-slate-50/70 text-xs">
          <div className="px-5 py-3">
            <p className="text-slate-500 font-medium">Notes in Window</p>
            <p className="mt-0.5 text-lg font-mono font-bold text-navy-900 tabular-nums">
              {tweet.noteCount}
            </p>
          </div>
          <div className="px-5 py-3">
            <p className="text-slate-500 font-medium">Potentially Misleading</p>
            <p className="mt-0.5 text-lg font-mono font-bold text-amber-800 tabular-nums">
              {tweet.potentiallyMisleadingCount}
            </p>
          </div>
          <div className="px-5 py-3">
            <p className="text-slate-500 font-medium">Not Misleading</p>
            <p className="mt-0.5 text-lg font-mono font-bold text-sky-800 tabular-nums">
              {tweet.notMisleadingCount}
            </p>
          </div>
        </div>

        {/* Associated Notes List */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
          {tweet.notes.map((note, idx) => {
            const isMisleading =
              note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING';
            return (
              <article
                key={note.noteId}
                className="rounded-md border border-slate-200 bg-white p-4 space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-2.5 border-b border-slate-100">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono text-xs font-semibold text-slate-400 tabular-nums">
                      #{idx + 1}
                    </span>
                    <span className="font-mono text-xs font-semibold text-navy-900 truncate">
                      {note.noteId}
                    </span>
                    <button
                      type="button"
                      onClick={() => void handleCopy(note.noteId, note.noteId)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-800 shrink-0"
                      aria-label={`Copy note ID ${note.noteId}`}
                    >
                      {copiedKey === note.noteId ? (
                        <Check className="h-3 w-3 text-emerald-700" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                    </button>
                  </div>

                  <span className="font-mono text-[11px] text-slate-500 tabular-nums whitespace-nowrap">
                    {formatUtcTimestamp(note.createdAt)}
                  </span>
                </div>

                <div className="flex items-center gap-1.5 text-xs font-semibold">
                  {isMisleading ? (
                    <>
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-700 shrink-0" />
                      <span className="text-amber-800">
                        {formatClassificationLabel(note.classification)}
                      </span>
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-sky-700 shrink-0" />
                      <span className="text-sky-800">
                        {formatClassificationLabel(note.classification)}
                      </span>
                    </>
                  )}
                  <span className="ml-2 font-mono text-[11px] font-normal text-slate-400">
                    ({note.classification})
                  </span>
                </div>

                <p className="text-sm leading-relaxed text-slate-800 whitespace-pre-wrap break-words">
                  {note.decodedSummary}
                </p>

                {note.extractedUrls.length > 0 && (
                  <div className="pt-1 space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Cited Sources
                    </p>
                    <ul className="space-y-1">
                      {note.extractedUrls.map((url) => (
                        <li key={url}>
                          <a
                            href={url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex max-w-full items-center gap-1.5 text-xs font-mono text-navy-700 hover:text-navy-900 hover:underline"
                          >
                            <span className="truncate">{url}</span>
                            <ExternalLink className="h-3 w-3 shrink-0" />
                          </a>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}
