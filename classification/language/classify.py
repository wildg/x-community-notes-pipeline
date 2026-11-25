"""Label the language of each Community Note text (Deliverable 1).

Usage:
    .venv/bin/python classification/language/classify.py                          # the week
    .venv/bin/python classification/language/classify.py --review-sample R.csv    # also write a review sheet
    .venv/bin/python classification/language/classify.py --labels R.csv           # set the threshold from it
    .venv/bin/python classification/language/classify.py \
        --input exports/corpus_2026-11-04/notes_corpus.parquet                    # full corpus

Input: any Parquet with note_id, summary_md5, summary. Each unique
summary_md5 is classified once, then joined back to (note_id, summary_md5).
Output, next to the input unless --out is given:
  note_language.parquet           one row per (note_id, summary_md5)
  note_language_manifest.json     thresholds, versions, agreement, language mix

Detector answers are reused from an existing note_language.parquet when the
detector versions match, so a rerun with --labels only redoes the combine step.
"""

import argparse
import csv
import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

import detect
from clean import clean
from combine import FASTTEXT_ONLY_MIN, FASTTEXT_THRESHOLD, MIN_LEN, REASONS, SHORT_LEN, UND, combine

REPO = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO / "exports" / "week_2026-07-14_2026-07-20" / "note_text.parquet"
DETECTORS = ("lingua", "fasttext", "langdetect")
CONFUSABLE = {"pt", "es", "gl", "id", "ms", "hr", "sr", "bs"}
REVIEW_TARGET_ACCURACY = 0.95
REVIEW_MIN_NOTES = 10
REVIEWER = "Claude Code (claude-opus-5-5), model-labeled, not human"


def load_texts(con, input_path: Path) -> list[dict]:
    rows = con.execute(f"""
        SELECT summary_md5, any_value(summary) AS summary
        FROM read_parquet('{input_path}') GROUP BY summary_md5
    """).fetchall()
    texts = []
    for md5, summary in rows:
        clean_text, n_urls = clean(summary)
        texts.append({"summary_md5": md5, "clean_text": clean_text, "n_urls": n_urls})
    return texts


def load_cache(out_path: Path, current_versions: dict) -> dict:
    """Detector answers by summary_md5 from a previous run with the same detector versions."""
    if not out_path.exists():
        return {}
    cols = ["summary_md5", "detector_versions"] + [f"{p}_{d}" for d in DETECTORS for p in ("lang", "conf")]
    table = pq.read_table(out_path, columns=cols).to_pylist()
    if not table or json.loads(table[0]["detector_versions"]) != current_versions:
        return {}
    return {r["summary_md5"]: r for r in table}


def run_detectors(texts: list[dict], cache: dict) -> None:
    todo, hits = [], 0
    for t in texts:
        hit = cache.get(t["summary_md5"])
        if hit:
            hits += 1
            for d in DETECTORS:
                t[d] = (hit[f"lang_{d}"], hit[f"conf_{d}"])
        elif t["clean_text"]:
            todo.append(t)
        else:
            for d in DETECTORS:
                t[d] = (None, 0.0)
    print(f"{len(texts):,} unique texts: {hits:,} from cache, {len(texts) - hits - len(todo):,} empty, "
          f"{len(todo):,} to detect")
    if not todo:
        return
    batch = [t["clean_text"] for t in todo]
    for name, fn in (("lingua", detect.run_lingua), ("fasttext", detect.run_fasttext),
                     ("langdetect", detect.run_langdetect)):
        started = datetime.now()
        for t, answer in zip(todo, fn(batch)):
            t[name] = answer
        print(f"  {name}: {(datetime.now() - started).total_seconds():.0f}s")


def apply_combine(texts: list[dict], threshold: float) -> None:
    for t in texts:
        t["lang"], t["lang_confidence"], t["is_reliable"], t["reason"] = combine(
            len(t["clean_text"]), t["lingua"], t["fasttext"], t["langdetect"], detect.LINGUA_LANGS, threshold)


def read_labels(path: Path) -> dict:
    with path.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("lang_review")]
    for r in rows:
        r["lang_review"] = detect.normalize(r["lang_review"])  # same codes as the output, e.g. sr -> hbs
    return {r["summary_md5"]: r for r in rows}


def choose_threshold(texts: list[dict], labels: dict) -> tuple[float, list[dict]]:
    """Lowest fastText cutoff where reviewed fasttext_conf labels reach the target accuracy.

    For each cutoff the full combine rule runs on the reviewed texts. The grid
    also records how many reviewed texts end up correct, wrong, or und. Returns
    1.01 (no fasttext_conf labels at all) if no cutoff reaches the target on at
    least REVIEW_MIN_NOTES texts.
    """
    reviewed = [(t, labels[t["summary_md5"]]["lang_review"]) for t in texts if t["summary_md5"] in labels]
    grid = []
    for step in range(20):
        cutoff = step / 20
        kept = kept_ok = correct = wrong = und = 0
        for t, review in reviewed:
            lang, _, _, reason = combine(len(t["clean_text"]), t["lingua"], t["fasttext"], t["langdetect"],
                                         detect.LINGUA_LANGS, threshold=cutoff)
            if reason == "fasttext_conf":
                kept += 1
                kept_ok += lang == review
            if lang == review:
                correct += 1
            elif lang == UND:
                und += 1
            else:
                wrong += 1
        grid.append({"cutoff": cutoff, "fasttext_conf_n": kept,
                     "fasttext_conf_accuracy": round(kept_ok / kept, 4) if kept else None,
                     "reviewed_correct": correct, "reviewed_wrong": wrong, "reviewed_und": und})
    for g in grid:
        if g["fasttext_conf_n"] >= REVIEW_MIN_NOTES and g["fasttext_conf_accuracy"] >= REVIEW_TARGET_ACCURACY:
            return g["cutoff"], grid
    return 1.01, grid


def evaluate(texts: list[dict], labels: dict) -> dict:
    """Accuracy against the reviewed labels, per reason, per detector and per final language."""
    by_md5 = {t["summary_md5"]: t for t in texts}
    reviewed = [(by_md5[m], l) for m, l in labels.items() if m in by_md5]
    counts = {r: sum(t["reason"] == r for t in texts) for r in REASONS}

    def acc(pairs, key):
        pairs = list(pairs)
        if not pairs:
            return None
        return {"n": len(pairs), "accuracy": round(sum(key(t) == l["lang_review"] for t, l in pairs) / len(pairs), 4)}

    per_reason = {r: acc(((t, l) for t, l in reviewed if t["reason"] == r), lambda t: t["lang"]) for r in REASONS}
    # Weight each reason's sample accuracy by its share of all texts.
    weighted = [(counts[r], v["accuracy"]) for r, v in per_reason.items() if v]
    estimate = sum(c * a for c, a in weighted) / sum(c for c, _ in weighted) if weighted else None
    per_lang = {}
    for lang in sorted({t["lang"] for t, _ in reviewed}):
        per_lang[lang] = acc(((t, l) for t, l in reviewed if t["lang"] == lang), lambda t: t["lang"])
    return {
        "reviewer": REVIEWER,
        "n_reviewed": len(reviewed),
        "n_unsure": sum(l.get("sure", "").lower() == "unsure" for _, l in reviewed),
        "accuracy_by_reason": per_reason,
        "estimated_overall_accuracy": round(estimate, 4) if estimate is not None else None,
        "accuracy_by_detector": {d: acc(reviewed, lambda t, d=d: t[d][0] or UND) for d in DETECTORS},
        "precision_by_final_lang": per_lang,
    }


def write_review_sample(path: Path, texts: list[dict], note_ids: dict, seed: int) -> dict:
    if path.exists():
        raise FileExistsError(f"{path} exists; it may hold labels. Move it first.")
    rng = random.Random(seed)
    picked: dict[str, str] = {}

    def take(group, pool, n):
        pool = [t for t in pool if t["summary_md5"] not in picked]
        for t in pool if len(pool) <= n else rng.sample(pool, n):
            picked[t["summary_md5"]] = group

    disagreements = [t for t in texts if t["reason"] in ("fasttext_only", "majority", "fasttext_conf", "disagree_low_conf")]
    take("disagreement", disagreements, len(disagreements) if len(disagreements) <= 400 else 300)
    take("control_agree", [t for t in texts if t["reason"] == "agree"], 100)
    take("short", [t for t in texts if t["reason"] == "too_short"], 25)
    take("short", [t for t in texts if MIN_LEN <= len(t["clean_text"]) < 40], 25)
    take("confusable", [t for t in texts if CONFUSABLE & {t[d][0] for d in DETECTORS}], 50)

    fields = ["note_id", "summary_md5", "sample_group", "clean_text", "lang_lingua", "conf_lingua",
              "lang_fasttext", "conf_fasttext", "lang_langdetect", "conf_langdetect", "lang", "reason",
              "lang_review", "sure", "comment"]
    by_md5 = {t["summary_md5"]: t for t in texts}
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for md5, group in picked.items():
            t = by_md5[md5]
            w.writerow({
                "note_id": note_ids[md5], "summary_md5": md5, "sample_group": group, "clean_text": t["clean_text"],
                **{f"lang_{d}": t[d][0] for d in DETECTORS},
                **{f"conf_{d}": round(t[d][1], 4) for d in DETECTORS},
                "lang": t["lang"], "reason": t["reason"],
            })
    groups = {}
    for g in picked.values():
        groups[g] = groups.get(g, 0) + 1
    return groups


def summarize(con, out_path: Path, input_path: Path) -> dict:
    """Agreement, reason mix and language mix from the written Parquet."""
    src = f"read_parquet('{out_path}')"
    reasons = dict(con.execute(f"SELECT reason, COUNT(*) FROM {src} GROUP BY 1 ORDER BY 2 DESC").fetchall())
    agreement = {}
    for a, b in (("lingua", "fasttext"), ("lingua", "langdetect"), ("fasttext", "langdetect")):
        n, same = con.execute(f"""
            SELECT COUNT(*), COUNT(*) FILTER (WHERE lang_{a} = lang_{b}) FROM {src}
            WHERE text_len_clean >= {MIN_LEN} AND lang_{a} IS NOT NULL AND lang_{b} IS NOT NULL
        """).fetchone()
        agreement[f"{a}_vs_{b}"] = round(same / n, 4) if n else None
    conf = {r: [round(x, 3) for x in q] for r, q in con.execute(f"""
        SELECT reason, quantile_cont(conf_fasttext, [0.1, 0.5, 0.9]) FROM {src} GROUP BY 1
    """).fetchall()}
    langs = dict(con.execute(f"SELECT lang, COUNT(*) FROM {src} GROUP BY 1 ORDER BY 2 DESC").fetchall())

    # creator_type: from the input when it has it (corpus), else the latest version in a sibling notes.parquet (week).
    in_cols = {c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{input_path}')").fetchall()}
    notes = input_path.parent / "notes.parquet"
    if "creator_type" in in_cols:
        ct_src = f"SELECT DISTINCT note_id, creator_type FROM read_parquet('{input_path}')"
    elif notes.exists():
        ct_src = f"""SELECT note_id, creator_type FROM read_parquet('{notes}')
                     QUALIFY row_number() OVER (PARTITION BY note_id ORDER BY valid_from DESC) = 1"""
    else:
        ct_src = None
    by_creator = {}
    if ct_src:
        for ct, lang, n in con.execute(f"""
            SELECT IFNULL(c.creator_type, 'Unknown'), l.lang, COUNT(*)
            FROM {src} l LEFT JOIN ({ct_src}) c USING (note_id)
            GROUP BY ALL ORDER BY 1, 3 DESC
        """).fetchall():
            by_creator.setdefault(ct, {})[lang] = n
    total = sum(reasons.values())
    return {
        "rows": total,
        "reason_counts": reasons,
        "und_share": round(langs.get(UND, 0) / total, 4) if total else None,
        "reliable_share": round(con.execute(f"SELECT AVG(is_reliable::INT) FROM {src}").fetchone()[0], 4),
        "pairwise_agreement": agreement,
        "fasttext_conf_p10_p50_p90_by_reason": conf,
        "lang_counts": langs,
        "lang_counts_by_creator_type": by_creator,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--out", type=Path, help="output folder (default: the input's folder)")
    ap.add_argument("--review-sample", type=Path, help="write a review CSV of sampled texts")
    ap.add_argument("--labels", type=Path, help="reviewed CSV (lang_review filled) to set the threshold")
    ap.add_argument("--fresh", action="store_true", help="ignore cached detector answers")
    ap.add_argument("--seed", type=int, default=20260714)
    args = ap.parse_args()
    out_dir = args.out or args.input.parent
    out_path = out_dir / "note_language.parquet"
    manifest_path = out_dir / "note_language_manifest.json"

    con = duckdb.connect()
    versions = detect.versions(detect.ensure_model())
    texts = load_texts(con, args.input)
    run_detectors(texts, {} if args.fresh else load_cache(out_path, versions))

    threshold, threshold_source, grid, labels = FASTTEXT_THRESHOLD, "combine.py default", None, None
    if args.labels:
        labels = read_labels(args.labels)
        threshold, grid = choose_threshold(texts, labels)
        threshold_source = f"model review ({args.labels.name})"
    apply_combine(texts, threshold)

    run_id, classified_at = str(uuid.uuid4()), datetime.now(timezone.utc).replace(microsecond=0)
    table = pa.table({
        "summary_md5": [t["summary_md5"] for t in texts],
        "lang": [t["lang"] for t in texts],
        "lang_confidence": [t["lang_confidence"] for t in texts],
        "is_reliable": [t["is_reliable"] for t in texts],
        "reason": [t["reason"] for t in texts],
        **{f"{p}_{d}": [t[d][i] for t in texts] for d in DETECTORS for i, p in ((0, "lang"), (1, "conf"))},
        "text_len_clean": pa.array([len(t["clean_text"]) for t in texts], pa.int32()),
        "n_urls": pa.array([t["n_urls"] for t in texts], pa.int32()),
    })
    con.register("labeled", table)
    tmp = out_path.with_suffix(".tmp.parquet")
    con.execute(f"""
        COPY (
            SELECT n.note_id, n.summary_md5, l.* EXCLUDE (summary_md5),
                   '{json.dumps(versions)}' AS detector_versions,
                   '{run_id}' AS run_id, TIMESTAMPTZ '{classified_at.isoformat()}' AS classified_at
            FROM (SELECT DISTINCT note_id, summary_md5 FROM read_parquet('{args.input}')) n
            JOIN labeled l ON l.summary_md5 IS NOT DISTINCT FROM n.summary_md5
            ORDER BY n.note_id
        ) TO '{tmp}' (FORMAT parquet)
    """)
    tmp.replace(out_path)

    manifest = {
        "run_id": run_id,
        "classified_at": classified_at.isoformat(),
        "input": str(args.input.relative_to(REPO) if args.input.is_relative_to(REPO) else args.input),
        "unique_texts": len(texts),
        "thresholds": {"min_len": MIN_LEN, "short_len": SHORT_LEN, "fasttext_only_min": FASTTEXT_ONLY_MIN,
                       "fasttext": threshold, "fasttext_source": threshold_source},
        "detector_versions": versions,
        **summarize(con, out_path, args.input),
        "caveats": [
            "Language of the note text only. The data has no location fields.",
            "AI writers may be limited to certain languages, so language by creator_type is confounded by design.",
            "pt-BR and pt-PT are not split. Croatian, Serbian and Bosnian are one code, hbs.",
        ],
    }
    if labels:
        manifest["threshold_grid"] = grid
        manifest["review"] = evaluate(texts, labels)
        manifest["caveats"] += [
            "Accuracy figures come from a model review, not human labels. Human review is a stretch goal.",
            "The fastText cutoff and SHORT_LEN were tuned on this same review, so its accuracy figures are optimistic. "
            "Review a fresh sample before trusting them on other data.",
        ]
    if args.review_sample:
        note_ids = dict(con.execute(f"""
            SELECT summary_md5, min(note_id) FROM read_parquet('{args.input}') GROUP BY 1
        """).fetchall())
        manifest["review_sample"] = {"path": args.review_sample.name,
                                     "groups": write_review_sample(args.review_sample, texts, note_ids, args.seed)}
    manifest_path.write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: manifest[k] for k in ("unique_texts", "thresholds", "reason_counts", "und_share",
                                                "reliable_share", "pairwise_agreement")}, indent=2))
    for k in ("review_sample", "review"):
        if k in manifest:
            print(json.dumps({k: manifest[k]}, indent=2))


if __name__ == "__main__":
    main()
