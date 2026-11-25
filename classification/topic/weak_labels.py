"""Track A: weak topic labels from keyword seeds (lexicons.json). No model involved.

X's own topic model works the same way: seed terms label some notes, and a
classifier trained on those labels covers the rest.

A note gets a weak label when one topic clearly wins:
  - its score is at least MIN_SCORE and no other topic matched, or
  - its score is at least DOMINANT_SCORE and the runner-up scored at most 1.
A scam topic that reaches MIN_SCORE wins outright, like the codebook's "scams win" rule.
A note with no topic match is `unclear` when it says "no note needed" or is very short.
Everything else stays unlabeled. Track A never produces `other`.

Score = number of distinct terms matched, with a strong term counting twice.
"""

import json
import re
from pathlib import Path

import taxonomy

PATH = Path(__file__).resolve().parent / "lexicons.json"
MIN_SCORE = 2
DOMINANT_SCORE = 3
SHORT_TEXT = 30  # characters of model text
SCAMS = "scams_spam_ads"

_CJK = re.compile(r"[぀-ヿ㐀-鿿]")


def _pattern(terms: list[str]) -> re.Pattern:
    """One regex per topic. Latin terms match at a word start, CJK terms anywhere."""
    latin, cjk = [], []
    for term in sorted(set(terms), key=len, reverse=True):  # longest first, so 'world cup' beats 'world'
        if _CJK.search(term):
            cjk.append(re.escape(term))
        elif term.endswith("|"):
            latin.append(re.escape(term[:-1]) + r"(?!\w)")
        else:
            latin.append(re.escape(term))
    parts = []
    if latin:
        parts.append(r"(?<!\w)(?:" + "|".join(latin) + ")")
    if cjk:
        parts.append("(?:" + "|".join(cjk) + ")")
    return re.compile("|".join(parts))


class Lexicon:
    def __init__(self, path: Path = PATH):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.version = raw["lexicon_version"]
        self.topics, self._strong = {}, {}
        for topic, lists in raw["topics"].items():
            terms = [t for key in ("x_seed", "strong", "terms") for t in lists.get(key, [])]
            self.topics[topic] = _pattern(terms)
            self._strong[topic] = {t.rstrip("|") for t in lists.get("strong", [])}
        self._unclear = _pattern(raw["unclear"])

    def scores(self, text: str) -> dict[str, int]:
        """Score per topic that matched at least once. `text` is the label text (URLs kept)."""
        text = text.lower()
        out = {}
        for topic, pattern in self.topics.items():
            hits = set(pattern.findall(text))
            if hits:
                out[topic] = len(hits) + len(hits & self._strong[topic])
        return out

    def label(self, text: str, model_text_len: int) -> str | None:
        """The weak label for one note, or None when the keywords do not settle it."""
        scores = self.scores(text)
        if not scores:
            if self._unclear.search(text.lower()) or model_text_len < SHORT_TEXT:
                return taxonomy.UNCLEAR
            return None
        if scores.get(SCAMS, 0) >= MIN_SCORE:
            return SCAMS
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        (top, top_score), second = ranked[0], ranked[1][1] if len(ranked) > 1 else 0
        if top_score >= MIN_SCORE and second == 0:
            return top
        if top_score >= DOMINANT_SCORE and second <= 1:
            return top
        return None
