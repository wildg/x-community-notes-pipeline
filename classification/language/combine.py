"""Combine the three detectors into one label per text.

Rules run in order (master doc section 3.3):
  1. too_short          clean text under MIN_LEN characters -> und
  2. agree              lingua = fastText -> that language (reliable)
  3. fasttext_only      fastText names a language lingua cannot detect, with
                        confidence >= FASTTEXT_ONLY_MIN -> fastText's answer
  4. majority           langdetect sides with fastText, or with lingua on a text
                        of SHORT_LEN characters or more -> the two-vote language (reliable)
  5. fasttext_conf      fastText confidence >= threshold -> fastText's answer
  6. disagree_low_conf  otherwise -> und

Why fastText is the fallback and not lingua: on the 2026-07-14..07-20 review
(language_review.csv), lingua alone was right on 0 to 6% of the notes where
both other detectors disagreed with it, at every cutoff. With all 75
languages on, it tags short English notes as Tswana, Shona or Latin, and
langdetect often makes a matching mistake. On short texts a lingua +
langdetect pair therefore loses to a confident fastText.
"""

MIN_LEN = 10
SHORT_LEN = 50
FASTTEXT_ONLY_MIN = 0.5
# Picked from the 2026-07-14..07-20 review (lowest cutoff with >= 95% accuracy).
# classify.py --labels re-picks it from a new reviewed set.
FASTTEXT_THRESHOLD = 0.7

REASONS = ("too_short", "agree", "fasttext_only", "majority", "fasttext_conf", "disagree_low_conf")
UND = "und"

Answer = tuple[str | None, float]


def combine(text_len: int, lingua: Answer, fasttext: Answer, langdetect: Answer,
            lingua_langs: frozenset[str], threshold: float = FASTTEXT_THRESHOLD) -> tuple[str, float, bool, str]:
    """Return (lang, lang_confidence, is_reliable, reason)."""
    (li, li_conf), (ft, ft_conf), (ld, _) = lingua, fasttext, langdetect
    if text_len < MIN_LEN:
        return UND, 0.0, False, "too_short"
    if li is not None and li == ft:
        return li, li_conf, True, "agree"
    if ft is not None and ft not in lingua_langs and ft_conf >= FASTTEXT_ONLY_MIN:
        return ft, ft_conf, False, "fasttext_only"
    if ld is not None and ld == ft:
        return ft, ft_conf, True, "majority"
    if ld is not None and ld == li and (text_len >= SHORT_LEN or ft_conf < threshold):
        return li, li_conf, True, "majority"
    if ft is not None and ft_conf >= threshold:
        return ft, ft_conf, False, "fasttext_conf"
    return UND, 0.0, False, "disagree_low_conf"
