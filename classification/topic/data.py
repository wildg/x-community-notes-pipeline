"""Paths, text preparation and the week table shared by the topic scripts."""

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "classification" / "language"))

from clean import clean, unescape  # noqa: E402  (classification/language/clean.py)

WEEK_DIR = REPO / "exports" / "week_2026-07-14_2026-07-20"
CORPUS = REPO / "exports" / "corpus_2026-11-04" / "notes_corpus.parquet"
LABELS_DIRNAME = "topic_labels"
CACHE_DIRNAME = "topic_cache"

MIN_LEN = 10            # clean text shorter than this is `unclear` (same floor as language)
LABEL_TEXT_MAX = 1500   # characters of a note shown to the labeler
MAJOR_LANGS = ("ja", "es", "pt", "fr")

_SPACE = re.compile(r"\s+")


def model_text(summary: str | None) -> str:
    """Text the classifier reads: entities decoded, URLs and @mentions removed."""
    return clean(summary)[0]


def label_text(summary: str | None) -> str:
    """Text the labeler reads: entities decoded, URLs kept (a bbc.com/sport link is evidence)."""
    return _SPACE.sub(" ", unescape(summary or "")).strip()[:LABEL_TEXT_MAX]


def lang_group(lang: str | None) -> str:
    if lang == "en":
        return "en"
    return "major" if lang in MAJOR_LANGS else "other"


def held_out(con, eval_md5s: list[str]) -> tuple[set, set]:
    """(posts, texts) no training set may touch. Needs table `week`.

    Notes on one post share a topic, so every post that carries a dev or test
    text is held out, along with every other text on those posts.
    """
    posts = {r[0] for r in con.execute(
        "SELECT DISTINCT tweet_id FROM week WHERE summary_md5 IN (SELECT unnest(?::VARCHAR[]))", [eval_md5s]).fetchall()}
    texts = {r[0] for r in con.execute(
        "SELECT DISTINCT summary_md5 FROM week WHERE tweet_id IN (SELECT unnest(?::BIGINT[]))", [sorted(posts)]).fetchall()}
    return posts, texts | set(eval_md5s)


def create_week(con, week_dir: Path = WEEK_DIR) -> None:
    """Create table `week`: one row per note, with its post, author, creator_type and language."""
    con.execute(f"""
        CREATE OR REPLACE TABLE week AS
        WITH latest AS (
            SELECT note_id, tweet_id, author_participant_id, creator_type, classification
            FROM read_parquet('{week_dir / "notes.parquet"}')
            QUALIFY row_number() OVER (PARTITION BY note_id ORDER BY valid_from DESC) = 1
        )
        SELECT t.note_id, t.summary_md5, t.summary, n.tweet_id, n.author_participant_id,
               n.creator_type, n.classification, l.lang
        FROM read_parquet('{week_dir / "note_text.parquet"}') t
        JOIN latest n USING (note_id)
        LEFT JOIN read_parquet('{week_dir / "note_language.parquet"}') l USING (note_id, summary_md5)
    """)
