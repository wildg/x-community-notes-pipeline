"""Build the static JSON files that the front-end dashboard reads.

Reads the Phase 2 exports and writes to front-end/public/data/:
  corpus_overview.json   date x creatorType x classification x status counts, full corpus
  corpus_language.json   date x creatorType x lang counts, full corpus
  week_topics.json       date x creatorType x language x topic counts, July week only
                         (topics have only been run on the week)
  notes_recent/          every note created in the last --recent-days of the snapshot,
                         with text, one file per month plus index.json (git-ignored)

Usage:
    .venv/bin/python local/build_dashboard_data.py

Aggregate files use {"meta": {...}, "columns": [...], "rows": [[...], ...]}.
Every total is checked against its source; any mismatch stops the build.
Label files join on (note_id, summary_md5), never note_id alone.
"""

import argparse
import json
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from common import REPO

CORPUS_CAVEATS = [
    "Current state as of the snapshot date only. No version history. Deleted notes are absent.",
    "creatorType is the author's enrollment on the snapshot date, not at authorship.",
    "status NO_STATUS means the note is missing from noteStatusHistory.",
    "classification UNKNOWN means the source row had no classification.",
]


def write_json(path: Path, payload: dict) -> int:
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def check(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(f"CHECK FAILED: {message}")


def aggregate(con, sql: str, columns: list[str], meta: dict) -> dict:
    rows = [list(r) for r in con.execute(sql).fetchall()]
    total = sum(r[-1] for r in rows)
    check(total == meta["total_notes"], f"{columns} rows sum to {total}, expected {meta['total_notes']}")
    return {"meta": meta, "columns": columns, "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=REPO / "exports" / "corpus_2026-11-04")
    ap.add_argument("--week", type=Path, default=REPO / "exports" / "week_2026-07-14_2026-07-20")
    ap.add_argument("--out", type=Path, default=REPO / "front-end" / "public" / "data")
    ap.add_argument("--recent-days", type=int, default=30)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((args.corpus / "manifest.json").read_text())
    snapshot = date.fromisoformat(manifest["snapshot_date"])
    corpus = args.corpus / "notes_corpus.parquet"
    language = args.corpus / "note_language.parquet"
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    con = duckdb.connect()
    con.execute(f"""
        CREATE TEMP VIEW notes AS
        SELECT CAST(n.note_id AS VARCHAR) AS note_id, CAST(n.tweet_id AS VARCHAR) AS tweet_id,
               n.created_at, CAST(n.created_at AS DATE) AS d,
               IFNULL(n.classification, 'UNKNOWN') AS classification,
               IFNULL(n.current_status, 'NO_STATUS') AS status,
               n.creator_type, n.summary, l.lang
        FROM read_parquet('{corpus}') n
        LEFT JOIN read_parquet('{language}') l USING (note_id, summary_md5)
    """)
    total, unlabeled, first_d, last_d, first_ai = con.execute("""
        SELECT COUNT(*), COUNT(*) FILTER (WHERE lang IS NULL), MIN(d), MAX(d),
               MIN(d) FILTER (WHERE creator_type = 'AI')
        FROM notes
    """).fetchone()
    check(total == manifest["rows"], f"corpus has {total} rows, manifest says {manifest['rows']}")
    check(unlabeled == 0, f"{unlabeled} corpus notes have no language label")
    bad_creators = con.execute(
        "SELECT LIST(DISTINCT creator_type) FROM notes WHERE creator_type NOT IN ('AI', 'Human')"
    ).fetchone()[0]
    check(not bad_creators, f"unexpected creator_type values {bad_creators}")

    corpus_meta = {
        "source": str(args.corpus.relative_to(REPO)),
        "snapshot_date": str(snapshot),
        "generated_at": generated_at,
        "period_start": str(first_d),
        "period_end": str(last_d),
        "first_ai_date": str(first_ai),
        "total_notes": total,
        "caveats": CORPUS_CAVEATS,
    }
    sizes = {}
    overview = aggregate(con, """
        SELECT strftime(d, '%Y-%m-%d'), creator_type, classification, status, COUNT(*)
        FROM notes GROUP BY ALL ORDER BY ALL
    """, ["date", "creatorType", "classification", "status", "count"], corpus_meta)
    sizes["corpus_overview.json"] = write_json(args.out / "corpus_overview.json", overview)

    lang = aggregate(con, """
        SELECT strftime(d, '%Y-%m-%d'), creator_type, lang, COUNT(*)
        FROM notes GROUP BY ALL ORDER BY ALL
    """, ["date", "creatorType", "lang", "count"], corpus_meta)
    sizes["corpus_language.json"] = write_json(args.out / "corpus_language.json", lang)

    # Topics exist only for the week. Active notes = current, not deleted SCD2 rows.
    w = args.week
    week_active, week_start, week_end = con.execute(f"""
        SELECT COUNT(*), MIN(CAST(created_at AS DATE)), MAX(CAST(created_at AS DATE))
        FROM read_parquet('{w / "notes.parquet"}') WHERE is_current AND NOT is_deleted
    """).fetchone()
    week_rows = con.execute(f"""
        WITH active AS (
            SELECT note_id, CAST(created_at AS DATE) AS d, creator_type
            FROM read_parquet('{w / "notes.parquet"}') WHERE is_current AND NOT is_deleted
        ),
        labels AS (
            SELECT note_id, t.topic, l.lang
            FROM read_parquet('{w / "note_topics.parquet"}') t
            JOIN read_parquet('{w / "note_language.parquet"}') l USING (note_id, summary_md5)
        )
        SELECT strftime(a.d, '%Y-%m-%d'), a.creator_type, l.lang, l.topic, COUNT(*)
        FROM active a JOIN labels l USING (note_id)
        GROUP BY ALL ORDER BY ALL
    """).fetchall()
    week_total = sum(r[-1] for r in week_rows)
    check(week_total == week_active, f"topic/language labels cover {week_total} of {week_active} active week notes")
    topic_names = dict(con.execute(f"""
        SELECT topic_code, name FROM read_parquet('{w / "dim_topic.parquet"}') ORDER BY sort_order
    """).fetchall())
    week = {
        "source": str(w.relative_to(REPO)),
        "generatedAt": generated_at,
        "totalNotes": week_total,
        "periodStart": str(week_start),
        "periodEnd": str(week_end),
        "topicLabelsProvisional": True,
        "topicNames": topic_names,
        "counts": [
            {"date": d, "creatorType": c, "language": lg, "topic": t, "count": n}
            for d, c, lg, t, n in week_rows
        ],
    }
    sizes["week_topics.json"] = write_json(args.out / "week_topics.json", week)

    # Recent slice: every note whose UTC creation date is on or after snapshot - recent_days.
    recent_start = snapshot - timedelta(days=args.recent_days)
    recent_dir = args.out / "notes_recent"
    if recent_dir.exists():
        shutil.rmtree(recent_dir)
    recent_dir.mkdir()
    columns = ["noteId", "tweetId", "createdAt", "date", "classification", "summary",
               "creatorType", "currentStatus", "lang"]
    shards = []
    recent_total = 0
    months = [m for (m,) in con.execute(f"""
        SELECT DISTINCT strftime(d, '%Y-%m') FROM notes WHERE d >= DATE '{recent_start}' ORDER BY 1
    """).fetchall()]
    for month in months:
        rows = con.execute(f"""
            SELECT note_id, tweet_id, strftime(created_at, '%Y-%m-%dT%H:%M:%S.%gZ'),
                   strftime(d, '%Y-%m-%d'), classification, summary, creator_type,
                   NULLIF(status, 'NO_STATUS'), lang
            FROM notes
            WHERE d >= DATE '{recent_start}' AND strftime(d, '%Y-%m') = '{month}'
            ORDER BY created_at DESC, note_id
        """).fetchall()
        name = f"{month}.json"
        sizes[f"notes_recent/{name}"] = write_json(recent_dir / name, {"columns": columns, "rows": rows})
        shards.append({"file": name, "rows": len(rows)})
        recent_total += len(rows)
    expected_recent = con.execute(f"SELECT COUNT(*) FROM notes WHERE d >= DATE '{recent_start}'").fetchone()[0]
    check(recent_total == expected_recent, f"recent shards hold {recent_total} notes, expected {expected_recent}")
    index = {
        "meta": dict(corpus_meta, period_start=str(recent_start), total_notes=recent_total,
                     recent_days=args.recent_days),
        "columns": columns,
        "shards": shards,
    }
    sizes["notes_recent/index.json"] = write_json(recent_dir / "index.json", index)

    print(json.dumps({
        "corpus_notes": total,
        "corpus_ai_notes": con.execute("SELECT COUNT(*) FROM notes WHERE creator_type = 'AI'").fetchone()[0],
        "corpus_range": [str(first_d), str(last_d)],
        "overview_rows": len(overview["rows"]),
        "language_rows": len(lang["rows"]),
        "week_notes": week_total,
        "week_rows": len(week_rows),
        "recent_notes": recent_total,
        "recent_range": [str(recent_start), str(last_d)],
        "sizes_mb": {k: round(v / 1e6, 2) for k, v in sizes.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
