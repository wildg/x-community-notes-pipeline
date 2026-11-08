"""Build the full note-text corpus for language and topic classification.

X's notes file is cumulative, so one day's snapshot holds every note back to
2021. This replaces the manual "download from X" step (Path B in
Documents/Phase2_Revised_Scope_and_Approach.md section 2.1): the snapshot is
already in gs://birdwatch_raw_data.

Usage:
    .venv/bin/python local/build_corpus.py --date 2026-11-04

Output: exports/corpus_<date>/notes_corpus.parquet and manifest.json.
Label files key on (note_id, summary_md5), never on note_id alone.
"""

import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

from common import REPO, materialize_silver
from build_week import blob_md5s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", type=date.fromisoformat, default=date(2026, 11, 4))
    ap.add_argument("--raw", type=Path, default=REPO / "data" / "raw")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    out = args.out or REPO / "exports" / f"corpus_{args.date}"
    out.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    src = materialize_silver(con, args.raw, args.date, ["notes", "noteStatusHistory", "userEnrollment"])
    path = {c: v["path"] for c, v in src.items()}
    corpus = out / "notes_corpus.parquet"
    con.execute(f"""
        COPY (
            SELECT n.note_id, n.tweet_id, n.author_participant_id, n.created_at, n.classification,
                   n.summary, md5(n.summary) AS summary_md5,
                   s.current_status,
                   IFNULL(u.creator_type, 'Unknown') AS creator_type
            FROM read_parquet('{path['notes']}') n
            LEFT JOIN read_parquet('{path['noteStatusHistory']}') s USING (note_id)
            LEFT JOIN read_parquet('{path['userEnrollment']}') u
              ON u.participant_id = n.author_participant_id
            ORDER BY n.note_id
        ) TO '{corpus}' (FORMAT parquet)
    """)

    stats = con.execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT summary_md5), MIN(created_at), MAX(created_at),
               COUNT(*) FILTER (WHERE summary IS NULL), COUNT(*) FILTER (WHERE creator_type = 'AI')
        FROM read_parquet('{corpus}')
    """).fetchone()
    md5s = blob_md5s(args.raw)
    manifest = {
        "snapshot_date": str(args.date),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "gs://birdwatch_raw_data (raw X daily ZIPs), built with local/build_corpus.py",
        "rows": stats[0],
        "distinct_summaries": stats[1],
        "created_at_range": [str(stats[2]), str(stats[3])],
        "null_summaries": stats[4],
        "ai_notes": stats[5],
        "sources": {cat: [dict(s, md5=md5s.get(s["blob"])) for s in v["shards"]] for cat, v in src.items()},
        "caveats": [
            "Current state as of the snapshot date only. No version history.",
            "creator_type is the author's enrollment on the snapshot date, not at authorship.",
            "current_status is NULL for notes missing from noteStatusHistory.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: manifest[k] for k in ("rows", "distinct_summaries", "created_at_range",
                                                "null_summaries", "ai_notes")}, indent=2, default=str))


if __name__ == "__main__":
    main()
