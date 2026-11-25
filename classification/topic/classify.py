"""Label the topic of each Community Note text (Deliverable 2).

Usage:
    .venv/bin/python classification/topic/classify.py                 # the week
    .venv/bin/python classification/topic/classify.py --model track_a # force a track
    .venv/bin/python classification/topic/classify.py \
        --input exports/corpus_2026-11-04/notes_corpus.parquet        # full corpus

Input: any Parquet with note_id, summary_md5, summary. Each unique
summary_md5 is embedded and classified once, then joined back to
(note_id, summary_md5). The model is the one evaluate.py selected
(models/selected.json) unless --model names a track.

Output, next to the input unless --out is given:
  note_topics.parquet            one row per (note_id, summary_md5)
  dim_topic.parquet              the topic reference table
  tweet_topics.parquet           one topic per post, from all of its notes
  note_topics_manifest.json      versions, topic mix, checks, caveats
"""

import argparse
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import data
import embed
import metrics
import model
import taxonomy

DEFAULT_INPUT = data.WEEK_DIR / "note_text.parquet"
RULE_TOO_SHORT = "rule_too_short"
LOW_CONFIDENCE = 0.5


def load_texts(con, input_path: Path) -> dict[str, str]:
    rows = con.execute(f"""
        SELECT summary_md5, any_value(summary) FROM read_parquet('{input_path}') GROUP BY summary_md5
    """).fetchall()
    return {md5: data.model_text(summary) for md5, summary in rows}


def create_attrs(con, input_path: Path) -> list[str]:
    """Create table `attrs` (note_id plus what the data offers). Returns the columns it found.

    The corpus file carries tweet_id and creator_type itself. The week keeps
    them in sibling files: notes.parquet (latest version) and note_language.parquet.
    """
    wanted = ("tweet_id", "creator_type", "misleading_manipulated_media", "is_media_note")
    in_cols = {c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{input_path}')").fetchall()}
    notes, lang = input_path.parent / "notes.parquet", input_path.parent / "note_language.parquet"
    if "tweet_id" in in_cols:
        found = [c for c in wanted if c in in_cols]
        source = f"SELECT note_id, {', '.join(f'any_value({c}) AS {c}' for c in found)} FROM read_parquet('{input_path}') GROUP BY 1"
    elif notes.exists():
        found = list(wanted)
        source = f"""SELECT note_id, {', '.join(found)} FROM read_parquet('{notes}')
                     QUALIFY row_number() OVER (PARTITION BY note_id ORDER BY valid_from DESC) = 1"""
    else:
        found, source = [], f"SELECT DISTINCT note_id FROM read_parquet('{input_path}')"
    con.execute(f"CREATE OR REPLACE TABLE attrs AS {source}")
    if lang.exists():
        con.execute(f"""CREATE OR REPLACE TABLE attrs AS
            SELECT a.*, l.lang FROM attrs a
            LEFT JOIN (SELECT note_id, any_value(lang) AS lang FROM read_parquet('{lang}') GROUP BY 1) l USING (note_id)""")
        found.append("lang")
    return found


def same_post_agreement(con, src: str) -> dict:
    """Label-free check: do two notes on one post get the same topic?

    If the model read AI text differently, AI-Human pairs would agree less
    often than Human-Human pairs on the same kind of post.
    """
    rows = con.execute(f"""
        WITH n AS (SELECT t.note_id, t.summary_md5, t.topic, a.tweet_id, a.creator_type
                   FROM {src} t JOIN attrs a USING (note_id) WHERE a.creator_type IS NOT NULL),
        pairs AS (SELECT CASE WHEN x.creator_type = y.creator_type THEN x.creator_type || '-' || y.creator_type
                              ELSE 'AI-Human' END AS pair,
                         x.topic = y.topic AS same,
                         x.topic <> '{taxonomy.UNCLEAR}' AND y.topic <> '{taxonomy.UNCLEAR}' AS topical
                  FROM n x JOIN n y ON x.tweet_id = y.tweet_id AND x.note_id < y.note_id
                                   AND x.summary_md5 <> y.summary_md5)
        SELECT pair, COUNT(*), AVG(same::INT), COUNT(*) FILTER (WHERE topical), AVG(same::INT) FILTER (WHERE topical)
        FROM pairs GROUP BY 1 ORDER BY 1
    """).fetchall()
    return {pair: {"pairs": n, "same_topic": round(same, 4), "pairs_both_topical": n_top,
                   "same_topic_both_topical": round(same_top, 4) if same_top is not None else None}
            for pair, n, same, n_top, same_top in rows}


def summarize(con, out_path: Path, found: list[str], eval_report: dict | None, selected: str) -> dict:
    src = f"read_parquet('{out_path}')"
    total = con.execute(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
    counts = dict(con.execute(f"SELECT topic, COUNT(*) FROM {src} GROUP BY 1 ORDER BY 2 DESC").fetchall())
    out = {
        "rows": total,
        "topic_counts": counts,
        "topic_share": {k: round(v / total, 4) for k, v in counts.items()},
        "label_source_counts": dict(con.execute(f"SELECT label_source, COUNT(*) FROM {src} GROUP BY 1").fetchall()),
        "low_confidence_share": round(con.execute(
            f"SELECT AVG((topic_confidence < {LOW_CONFIDENCE})::INT) FROM {src} WHERE topic_confidence IS NOT NULL").fetchone()[0], 4),
        "confidence_p10_p50_p90_by_topic": {t: [round(x, 3) for x in q] for t, q in con.execute(f"""
            SELECT topic, quantile_cont(topic_confidence, [0.1, 0.5, 0.9]) FROM {src}
            WHERE topic_confidence IS NOT NULL GROUP BY 1""").fetchall()},
        "secondary_topic_share": round(con.execute(f"SELECT AVG((secondary_topic IS NOT NULL)::INT) FROM {src}").fetchone()[0], 4),
        "subtopic_counts": dict(con.execute(
            f"SELECT subtopic, COUNT(*) FROM {src} WHERE subtopic IS NOT NULL GROUP BY 1 ORDER BY 2 DESC").fetchall()),
    }

    confusion = None
    if eval_report and eval_report["selection"]["selected"] == selected \
            and eval_report["taxonomy_version"] == taxonomy.VERSION:
        confusion = np.array(eval_report["selected_confusion"]["weighted"])
    if "creator_type" in found:
        by_creator = {}
        for ct, topic, n in con.execute(f"""
            SELECT IFNULL(a.creator_type, 'Unknown'), t.topic, COUNT(*) FROM {src} t LEFT JOIN attrs a USING (note_id)
            GROUP BY ALL""").fetchall():
            by_creator.setdefault(ct, {})[topic] = n
        out["by_creator_type"] = {}
        for ct, c in sorted(by_creator.items()):
            vec = np.array([c.get(t, 0) for t in taxonomy.TOPICS], dtype=float)
            entry = {"notes": int(vec.sum()), "topic_counts": {t: int(v) for t, v in zip(taxonomy.TOPICS, vec)},
                     "topic_share": {t: round(v / vec.sum(), 4) for t, v in zip(taxonomy.TOPICS, vec)}}
            if confusion is not None:
                fixed = metrics.corrected_shares(vec, confusion)
                entry["topic_share_corrected"] = {t: round(float(v), 4) for t, v in zip(taxonomy.TOPICS, fixed)}
            out["by_creator_type"][ct] = entry
        out["same_post_agreement"] = same_post_agreement(con, src)
    if "lang" in found:
        by_lang = {}
        for lang, topic, n in con.execute(f"""
            WITH top AS (SELECT lang FROM attrs GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 8)
            SELECT a.lang, t.topic, COUNT(*) FROM {src} t JOIN attrs a USING (note_id)
            WHERE a.lang IN (SELECT lang FROM top) GROUP BY ALL ORDER BY 1, 3 DESC""").fetchall():
            by_lang.setdefault(lang, {})[topic] = n
        out["topic_counts_by_language_top8"] = by_lang
    for flag in taxonomy.FLAGS:
        col = taxonomy.FLAG_COLUMNS[flag]
        if con.execute(f"SELECT COUNT(*) FROM {src} WHERE {col} IS NOT NULL").fetchone()[0] == 0:
            out[col] = "not shipped: the head did not reach the F1 floor"
            continue
        entry = {"true_share": round(con.execute(f"SELECT AVG({col}::INT) FROM {src}").fetchone()[0], 4)}
        if "creator_type" in found:
            entry["true_share_by_creator_type"] = {ct: round(v, 4) for ct, v in con.execute(f"""
                SELECT a.creator_type, AVG(t.{col}::INT) FROM {src} t JOIN attrs a USING (note_id)
                WHERE a.creator_type IS NOT NULL GROUP BY 1 ORDER BY 1""").fetchall()}
        if flag == "synthetic_media" and "misleading_manipulated_media" in found:
            # X's own author tag "manipulated media" is a rough outside check on the flag.
            entry["versus_author_tag_misleading_manipulated_media"] = {
                f"flag_{f}_tag_{t}": n for f, t, n in con.execute(f"""
                    SELECT t.{col}, a.misleading_manipulated_media = 1, COUNT(*)
                    FROM {src} t JOIN attrs a USING (note_id) GROUP BY ALL ORDER BY 1, 2""").fetchall()}
        out[col] = entry
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--out", type=Path, help="output folder (default: the input's folder)")
    ap.add_argument("--model", help="track_a or track_b (default: models/selected.json)")
    args = ap.parse_args()
    out_dir = args.out or args.input.parent
    out_path = out_dir / "note_topics.parquet"

    selected = args.model or json.loads((model.MODELS_DIR / "selected.json").read_text())["selected"]
    clf = model.load(selected)
    card = clf["card"]
    if card["taxonomy_version"] != taxonomy.VERSION or card["embedding_model"] != embed.model_tag():
        raise SystemExit(f"{selected} was trained for taxonomy {card['taxonomy_version']} and {card['embedding_model']}. Retrain it.")
    model_version = f"{selected}/{card['embedding_model']}/{card['trained_at']}"

    con = duckdb.connect()
    texts = load_texts(con, args.input)
    md5s = sorted(texts)
    vecs = embed.embed(texts, out_dir)
    x = np.vstack([vecs[m] for m in md5s])
    preds = model.predict(clf, x)
    topic_proba = model.proba(clf["heads"]["topic"], x, taxonomy.TOPICS)
    unclear = taxonomy.TOPICS.index(taxonomy.UNCLEAR)
    for i, md5 in enumerate(md5s):
        if len(texts[md5]) < data.MIN_LEN:  # too little text to carry a topic
            preds[i] = {"topic": taxonomy.UNCLEAR, "topic_confidence": None, "secondary_topic": None,
                        "secondary_confidence": None, "subtopic": None,
                        **{f: (False if f in clf["heads"] else None) for f in taxonomy.FLAGS},
                        "label_source": RULE_TOO_SHORT}
            topic_proba[i] = 0
            topic_proba[i, unclear] = 1
        else:
            preds[i]["label_source"] = selected

    run_id, labeled_at = str(uuid.uuid4()), datetime.now(timezone.utc).replace(microsecond=0)
    table = pa.table({
        "summary_md5": md5s,
        "topic": [p["topic"] for p in preds],
        "topic_confidence": pa.array([p["topic_confidence"] for p in preds], pa.float64()),
        "secondary_topic": pa.array([p["secondary_topic"] for p in preds], pa.string()),
        "secondary_confidence": pa.array([p["secondary_confidence"] for p in preds], pa.float64()),
        "subtopic": pa.array([p["subtopic"] for p in preds], pa.string()),
        **{taxonomy.FLAG_COLUMNS[f]: pa.array([p[f] for p in preds], pa.bool_()) for f in taxonomy.FLAGS},
        "label_source": [p["label_source"] for p in preds],
        "text_len_clean": pa.array([len(texts[m]) for m in md5s], pa.int32()),
    })
    con.register("labeled", table)
    tmp = out_path.with_suffix(".tmp.parquet")
    con.execute(f"""
        COPY (
            SELECT n.note_id, n.summary_md5, l.* EXCLUDE (summary_md5, text_len_clean),
                   '{model_version}' AS model_version, '{taxonomy.VERSION}' AS taxonomy_version,
                   TIMESTAMPTZ '{labeled_at.isoformat()}' AS labeled_at, '{run_id}' AS run_id, l.text_len_clean
            FROM (SELECT DISTINCT note_id, summary_md5 FROM read_parquet('{args.input}')) n
            JOIN labeled l ON l.summary_md5 IS NOT DISTINCT FROM n.summary_md5
            ORDER BY n.note_id
        ) TO '{tmp}' (FORMAT parquet)
    """)
    tmp.replace(out_path)
    pq.write_table(pa.Table.from_pylist(taxonomy.dim_rows()), out_dir / "dim_topic.parquet")

    # Post-level topic: average the topic probabilities of every note on the post.
    found = create_attrs(con, args.input)
    if "tweet_id" in found:
        row_of = {m: i for i, m in enumerate(md5s)}
        by_post = {}
        for tweet_id, md5 in con.execute(f"""
            SELECT a.tweet_id, n.summary_md5 FROM (SELECT DISTINCT note_id, summary_md5 FROM read_parquet('{args.input}')) n
            JOIN attrs a USING (note_id) WHERE a.tweet_id IS NOT NULL""").fetchall():
            by_post.setdefault(tweet_id, []).append(row_of[md5])
        posts = sorted(by_post)
        mean = np.vstack([topic_proba[by_post[t]].mean(axis=0) for t in posts])
        best = mean.argmax(axis=1)
        pq.write_table(pa.table({
            "tweet_id": pa.array(posts, pa.int64()),
            "topic": [taxonomy.TOPICS[j] for j in best],
            "topic_confidence": mean[np.arange(len(posts)), best].astype(np.float64),
            "n_notes": pa.array([len(by_post[t]) for t in posts], pa.int32()),
            "model_version": [model_version] * len(posts),
            "taxonomy_version": [taxonomy.VERSION] * len(posts),
        }), out_dir / "tweet_topics.parquet")

    eval_path = out_dir / data.LABELS_DIRNAME / "topic_eval.json"
    eval_report = json.loads(eval_path.read_text()) if eval_path.exists() else None
    manifest = {
        "run_id": run_id,
        "labeled_at": labeled_at.isoformat(),
        "input": str(args.input.relative_to(data.REPO) if args.input.is_relative_to(data.REPO) else args.input),
        "unique_texts": len(md5s),
        "model_version": model_version,
        "taxonomy_version": taxonomy.VERSION,
        "taxonomy_status": taxonomy.STATUS,
        "model_card": card,
        "thresholds": {"min_len": data.MIN_LEN, "secondary_min": model.SECONDARY_MIN},
        **summarize(con, out_path, found, eval_report, selected),
        "caveats": [
            "Topic of the note text only. The original post is not in the data, and a note is a weaker signal than the post.",
            "The taxonomy is " + taxonomy.STATUS + ".",
            "creator_type reflects the author's enrollment at the snapshot, and apiEarnedIn as an AI marker is unconfirmed.",
            "topic_share_corrected adjusts raw shares with the test confusion matrix. It is a point estimate, and small topics are noisy.",
        ],
    }
    if eval_report:
        chosen = eval_report["systems"][eval_report["selection"]["selected"]]
        manifest["evaluation"] = {
            "report": str(eval_path.relative_to(data.REPO) if eval_path.is_relative_to(data.REPO) else eval_path),
            "reference_labels": eval_report["reference_labels"],
            "labeler_agreement_test": eval_report["labeler_agreement"]["test"],
            "selection": eval_report["selection"],
            "selected_test": chosen["test"], "selected_test_agreed_only": chosen["test_agreed_only"],
            "selected_test_by_creator_type": chosen["test_by_creator_type"],
            "selected_test_bootstrap": chosen["test_bootstrap"],
        }
        manifest["caveats"] += eval_report["caveats"][:3]
    (out_dir / "note_topics_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({manifest['rows']} rows, model {selected})")
    print(f"  topics: {manifest['topic_counts']}")


if __name__ == "__main__":
    main()
