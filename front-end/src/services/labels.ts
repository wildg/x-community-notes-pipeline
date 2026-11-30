/** Display labels shared by every page. */

export function formatClassificationLabel(classification: string): string {
  if (classification === 'MISINFORMED_OR_POTENTIALLY_MISLEADING') return 'Potentially Misleading';
  if (classification === 'NOT_MISLEADING') return 'Not Misleading';
  return 'Unknown';
}

const STATUS_LABELS: Record<string, string> = {
  CURRENTLY_RATED_HELPFUL: 'Rated Helpful',
  CURRENTLY_RATED_NOT_HELPFUL: 'Rated Not Helpful',
  NEEDS_MORE_RATINGS: 'Needs More Ratings',
  NO_STATUS: 'No Status',
};

/** Community Notes status. NULL and NO_STATUS mean the note is missing from status history. */
export function formatStatusLabel(status: string | null): string {
  return STATUS_LABELS[status ?? 'NO_STATUS'] ?? status ?? 'No Status';
}

let languageNames: Intl.DisplayNames | null = null;
try {
  languageNames = new Intl.DisplayNames(['en'], { type: 'language' });
} catch {
  languageNames = null;
}

// Codes the detectors emit that Intl does not name well.
const LANGUAGE_OVERRIDES: Record<string, string> = {
  und: 'Undetermined',
  hbs: 'Serbo-Croatian',
};

export function languageName(code: string): string {
  if (LANGUAGE_OVERRIDES[code]) return LANGUAGE_OVERRIDES[code];
  try {
    const name = languageNames?.of(code);
    if (name && name !== code) return name;
  } catch {
    // Invalid code for Intl; fall through to the raw code.
  }
  return code.toUpperCase();
}

/** "English (en)". */
export function formatLanguageLabel(code: string): string {
  return `${languageName(code)} (${code})`;
}
