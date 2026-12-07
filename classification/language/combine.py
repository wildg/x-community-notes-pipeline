"""Combine the three detectors into one label per text.

Rules run in order (master doc section 3.3):
  1. too_short    clean text under MIN_LEN characters -> und
  2. agree        lingua = fastText -> that language
  3. majority     langdetect sides with fastText or with lingua -> the two-vote language
  4. no_majority  otherwise -> und

Every label that is not und has at least two detectors behind it.

This simple vote replaced a rule with fastText fallbacks on 2026-11-30, by the
user's decision, because it is easier to explain. The cost, measured on the
corpus with the 530-note fresh review: 4,732 more und notes (0.88% to 1.03%),
1,977 notes switched language (mostly short English notes that lingua and
langdetect both misread), and estimated accuracy down from 99.3% to 99.15%.
Languages only fastText knows (224 notes in 24 languages) can no longer win.
The old rule is in git history.
"""

MIN_LEN = 10

REASONS = ("too_short", "agree", "majority", "no_majority")
UND = "und"

Answer = tuple[str | None, float]


def combine(text_len: int, lingua: Answer, fasttext: Answer, langdetect: Answer) -> tuple[str, float, bool, str]:
    """Return (lang, lang_confidence, is_reliable, reason)."""
    (li, li_conf), (ft, ft_conf), (ld, _) = lingua, fasttext, langdetect
    if text_len < MIN_LEN:
        return UND, 0.0, False, "too_short"
    if li is not None and li == ft:
        return li, li_conf, True, "agree"
    if ld is not None and ld == ft:
        return ft, ft_conf, True, "majority"
    if ld is not None and ld == li:
        return li, li_conf, True, "majority"
    return UND, 0.0, False, "no_majority"
