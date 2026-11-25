"""Train the topic classifier on one track's labels.

Usage:
    .venv/bin/python classification/topic/train.py --track b    # Claude-labeled sample
    .venv/bin/python classification/topic/train.py --track a    # keyword weak labels

Track A labels come from lexicons.json (weak_labels.py), over the week's notes
plus the unlabeled corpus pool. Track B labels come from labels_train_sonnet.jsonl.
Both drop every note on a post that carries a dev or test text.

Writes models/track_<x>.npz and models/track_<x>.json.
"""

import argparse
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np

import data
import embed
import model
import taxonomy
import weak_labels
from label_claude import labels_path, read_labels, read_sheet

TRAIN_PASS = "train_sonnet"
TRACK_A_CAP = 2000  # weak labels kept per topic, so sports does not swamp the rest
CURVE_SIZES = (500, 1000, 1500, 2000, 3000, 4500, 6000)


def load_track_b(con, week: Path, blocked_posts: set, blocked_texts: set) -> list[dict]:
    sheet = week / data.LABELS_DIRNAME / "train_sheet.csv"
    labels = read_labels(labels_path(sheet, TRAIN_PASS))
    rows = []
    for r in read_sheet(sheet):
        lab = labels.get(r["summary_md5"])
        if not lab or lab["status"] != "ok":
            continue
        if int(r["tweet_id"]) in blocked_posts or r["summary_md5"] in blocked_texts:
            continue
        rows.append({"summary_md5": r["summary_md5"], "tweet_id": int(r["tweet_id"]), "text": r["text"], **lab})
    return rows


def unlabeled_texts(con, week: Path, blocked_posts: set, blocked_texts: set) -> list[dict]:
    """Week texts and corpus pool texts that training may use: (summary_md5, tweet_id, summary)."""
    pool = week / data.LABELS_DIRNAME / "pool.parquet"
    source = "SELECT summary_md5, tweet_id, summary FROM week"
    if pool.exists():
        source += f" UNION ALL SELECT summary_md5, tweet_id, summary FROM read_parquet('{pool}')"
    rows = con.execute(f"""
        SELECT summary_md5, min(tweet_id), any_value(summary), list(DISTINCT tweet_id)
        FROM ({source}) GROUP BY 1 ORDER BY 1
    """).fetchall()
    return [{"summary_md5": md5, "tweet_id": tweet, "summary": summary} for md5, tweet, summary, posts in rows
            if md5 not in blocked_texts and not blocked_posts.intersection(posts)]


def load_track_a(con, week: Path, blocked_posts: set, blocked_texts: set, seed: int) -> tuple[list[dict], dict]:
    lex = weak_labels.Lexicon()
    by_topic, n_seen = {}, 0
    for t in unlabeled_texts(con, week, blocked_posts, blocked_texts):
        n_seen += 1
        text = data.label_text(t["summary"])
        topic = lex.label(text, len(data.model_text(t["summary"])))
        if topic:
            by_topic.setdefault(topic, []).append({**t, "topic": topic, "text": text})
    rng = random.Random(seed)
    rows = []
    for topic in sorted(by_topic):
        found = by_topic[topic]
        rows += rng.sample(found, TRACK_A_CAP) if len(found) > TRACK_A_CAP else found
    stats = {"lexicon_version": lex.version, "texts_seen": n_seen,
             "weak_labeled": sum(len(v) for v in by_topic.values()),
             "weak_labeled_by_topic": {k: len(v) for k, v in sorted(by_topic.items())},
             "cap_per_topic": TRACK_A_CAP}
    return rows, stats


def weak_vs_claude(track_b_rows: list[dict]) -> dict:
    """How the keyword labels compare with Claude's on the training sheet. A free check, apart from the test set."""
    lex = weak_labels.Lexicon()
    n, labeled, same = 0, 0, 0
    for r in track_b_rows:
        n += 1
        weak = lex.label(r["text"], len(data.model_text(r["text"])))
        if weak:
            labeled += 1
            same += weak == r["topic"]
    return {"claude_labeled_texts": n, "weak_labeled": labeled, "coverage": round(labeled / n, 4) if n else None,
            "agreement_with_claude": round(same / labeled, 4) if labeled else None}


def vectors(rows: list[dict], week: Path) -> np.ndarray:
    texts = {r["summary_md5"]: data.model_text(r.get("summary") or r["text"]) for r in rows}
    cache = embed.embed(texts, week)
    return np.vstack([cache[r["summary_md5"]] for r in rows])


def learning_curve(x: np.ndarray, y: np.ndarray, groups: np.ndarray, c: float, seed: int) -> dict:
    """Cross-validated macro-F1 at growing training sizes (nested subsets of one shuffle)."""
    order = np.random.default_rng(seed).permutation(len(y))
    out = {}
    for size in [s for s in CURVE_SIZES if s < len(y)] + [len(y)]:
        rows = order[:size]
        out[str(size)] = round(model._macro_f1(y[rows], model.cv_predict(x[rows], y[rows], groups[rows], c)), 4)
    return out


def train_extra_heads(rows: list[dict], x: np.ndarray, groups: np.ndarray) -> tuple[dict, dict]:
    """Flag heads and the war subtopic head. Returns (heads that ship, a report on every head)."""
    heads, report = {}, {}
    for flag in taxonomy.FLAGS:
        y = np.array(["1" if r[flag] else "0" for r in rows])
        positives = int((y == "1").sum())
        report[flag] = {"positives": positives}
        if positives < model.HEAD_MIN_POSITIVES:
            report[flag]["shipped"] = False
            continue
        head = model.fit_head(x, y, groups)
        f1 = model.binary_f1(y, model.cv_predict(x, y, groups, head["C"]))
        report[flag].update({"cv_f1_positive": round(f1, 4), "shipped": f1 >= model.HEAD_MIN_F1})
        if f1 >= model.HEAD_MIN_F1:
            heads[flag] = head
    war = [i for i, r in enumerate(rows) if r["subtopic"] and taxonomy.WAR in (r["topic"], r["secondary"])]
    report["subtopic"] = {"notes": len(war)}
    if len(war) >= model.HEAD_MIN_POSITIVES:
        y = np.array([rows[i]["subtopic"] for i in war])
        head = model.fit_head(x[war], y, groups[war])
        acc = float((model.cv_predict(x[war], y, groups[war], head["C"]) == y).mean())
        report["subtopic"].update({"cv_accuracy": round(acc, 4), "by_code": dict(Counter(y.tolist())),
                                   "shipped": acc >= model.HEAD_MIN_F1})
        if acc >= model.HEAD_MIN_F1:
            heads["subtopic"] = head
    else:
        report["subtopic"]["shipped"] = False
    return heads, report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", choices=("a", "b"), required=True)
    ap.add_argument("--week", type=Path, default=data.WEEK_DIR)
    ap.add_argument("--seed", type=int, default=20260714)
    args = ap.parse_args()

    con = duckdb.connect()
    data.create_week(con, args.week)
    eval_md5s = [r["summary_md5"] for r in read_sheet(args.week / data.LABELS_DIRNAME / "eval_sheet.csv")]
    blocked_posts, blocked_texts = data.held_out(con, eval_md5s)

    card = {"track": f"track_{args.track}", "taxonomy_version": taxonomy.VERSION, "codebook_id": taxonomy.CODEBOOK_ID,
            "embedding_model": embed.model_tag(), "held_out_posts": len(blocked_posts),
            "trained_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    track_b_rows = load_track_b(con, args.week, blocked_posts, blocked_texts)
    if args.track == "b":
        rows = track_b_rows
        card["labels"] = f"{TRAIN_PASS} (Claude Code, model-labeled, not human)"
    else:
        rows, stats = load_track_a(con, args.week, blocked_posts, blocked_texts, args.seed)
        card["labels"] = "keyword weak labels (lexicons.json)"
        card["weak_labels"] = {**stats, "check_against_claude_training_labels": weak_vs_claude(track_b_rows)}

    x = vectors(rows, args.week)
    y = np.array([r["topic"] for r in rows])
    groups = np.array([r["tweet_id"] for r in rows])
    card["n_train"] = len(rows)
    card["train_by_topic"] = dict(Counter(y.tolist()).most_common())
    print(f"track {args.track}: {len(rows)} training texts, {len(set(y))} topics", flush=True)

    heads = {"topic": model.fit_head(x, y, groups)}
    print(f"  topic head: C={heads['topic']['C']}, cv macro-F1 {heads['topic']['cv_macro_f1']}", flush=True)
    if args.track == "b":
        card["learning_curve_cv_macro_f1"] = learning_curve(x, y, groups, heads["topic"]["C"], args.seed)
        print(f"  learning curve: {card['learning_curve_cv_macro_f1']}", flush=True)
        extra, card["extra_heads"] = train_extra_heads(rows, x, groups)
        heads.update(extra)
        print(f"  extra heads: {card['extra_heads']}", flush=True)
    model.save(f"track_{args.track}", heads, card)
    print(f"wrote {model.MODELS_DIR / f'track_{args.track}.json'}")


if __name__ == "__main__":
    main()
