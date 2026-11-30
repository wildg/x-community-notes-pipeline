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
import {
  formatClassificationLabel,
  formatLanguageLabel,
  formatStatusLabel,
} from '../../services/labels';
import { CommunityNote } from '../../types/communityNotes';

interface NoteDetailDrawerProps {
  note: CommunityNote | null;
  onClose: () => void;
}

export function NoteDetailDrawer({ note, onClose }: NoteDetailDrawerProps) {
  const [copiedField, setCopiedField] = useState<string | null>(null);

  if (!note) return null;

  const isMisleading =
    note.classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING';

  const handleCopy = async (field: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(field);
      setTimeout(() => {
        setCopiedField((current) => (current === field ? null : current));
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
      aria-label={`Community Note ${note.noteId} details`}
    >
      <div
        className="fixed inset-0 bg-slate-900/35 backdrop-blur-[1px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 flex h-full w-full max-w-xl flex-col bg-white border-l border-slate-200 shadow-xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Note Record Inspection
            </p>
            <h3 className="mt-1 font-mono text-sm font-semibold text-navy-900">
              {note.noteId}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
            aria-label="Close note details"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-6">
          {/* Metadata Grid */}
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-md border border-slate-200 bg-slate-50/70 p-4 text-xs">
            <div>
              <dt className="font-semibold text-slate-500">Note ID</dt>
              <dd className="mt-1 flex items-center gap-2 font-mono text-slate-900">
                <span className="truncate">{note.noteId}</span>
                <button
                  type="button"
                  onClick={() => void handleCopy('noteId', note.noteId)}
                  className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-800 shrink-0"
                  aria-label="Copy note ID"
                >
                  {copiedField === 'noteId' ? (
                    <Check className="h-3.5 w-3.5 text-emerald-700" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Tweet ID</dt>
              <dd className="mt-1 flex items-center gap-2 font-mono text-slate-900">
                <span className="truncate">{note.tweetId}</span>
                <button
                  type="button"
                  onClick={() => void handleCopy('tweetId', note.tweetId)}
                  className="rounded p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-800 shrink-0"
                  aria-label="Copy tweet ID"
                >
                  {copiedField === 'tweetId' ? (
                    <Check className="h-3.5 w-3.5 text-emerald-700" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Created Timestamp</dt>
              <dd className="mt-1 font-mono text-slate-900 tabular-nums">
                {formatUtcTimestamp(note.createdAt)}
              </dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Classification</dt>
              <dd className="mt-1 flex items-center gap-1.5 font-semibold">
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
              </dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Creator Type</dt>
              <dd className="mt-1 font-semibold text-slate-900">{note.creatorType}</dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Detected Language</dt>
              <dd className="mt-1 text-slate-900">{formatLanguageLabel(note.lang)}</dd>
            </div>

            <div>
              <dt className="font-semibold text-slate-500">Status (snapshot date)</dt>
              <dd className="mt-1 text-slate-900">{formatStatusLabel(note.currentStatus)}</dd>
            </div>
          </dl>

          {/* Summary Text */}
          <div>
            <div className="flex items-center justify-between gap-2 mb-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Note Summary
              </h4>
              <button
                type="button"
                onClick={() => void handleCopy('summary', note.decodedSummary)}
                className="inline-flex items-center gap-1 text-xs font-medium text-navy-700 hover:text-navy-900"
              >
                {copiedField === 'summary' ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-700" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    Copy summary
                  </>
                )}
              </button>
            </div>
            <div className="rounded-md border border-slate-200 bg-white p-4 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap break-words">
              {note.decodedSummary}
            </div>
          </div>

          {/* Extracted Source URLs */}
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
              Cited URLs in Summary ({note.extractedUrls.length})
            </h4>
            {note.extractedUrls.length === 0 ? (
              <p className="text-xs text-slate-500 italic">
                No external URLs detected in this note summary.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {note.extractedUrls.map((url) => (
                  <li key={url}>
                    <a
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 text-xs font-mono text-navy-700 hover:bg-navy-50 hover:text-navy-900 transition-colors"
                    >
                      <span className="truncate">{url}</span>
                      <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Raw values */}
          <div className="border-t border-slate-200 pt-4 text-xs text-slate-500 space-y-1.5">
            <div className="flex items-center justify-between gap-4">
              <span>Raw classification value</span>
              <span className="font-mono text-slate-700">{note.classification}</span>
            </div>
            <div className="flex items-center justify-between gap-4">
              <span>Raw status value</span>
              <span className="font-mono text-slate-700">{note.currentStatus ?? 'NULL'}</span>
            </div>
            <p className="pt-1">
              Creator type is the author's enrollment on the corpus snapshot date, not at the time of writing.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
