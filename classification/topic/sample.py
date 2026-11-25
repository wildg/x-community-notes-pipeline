"""Draw the samples that Claude labels, and the unlabeled pool for Track A.

Usage:
    .venv/bin/python classification/topic/sample.py

Writes into <week>/topic_labels/:
  eval_sheet.csv    200 dev + 800 test texts from the week, stratified by
                    creator_type, language group and classification
  train_sheet.csv   two tranches of 3,000 texts: half from the week, half
                    from the 2021-2026 corpus (by year and creator_type)
  pool.parquet      corpus rows that need embeddings: the corpus half of the
                    training sheet, plus 100,000 unlabeled notes for Track A

Splits are by post. No post with a dev or test note appears in a training
tranche or in the pool, because notes on one post share a topic.
"""

import argparse
import csv
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

import data
import taxonomy

EVAL_N, DEV_SHARE = 1000, 0.2
STRATUM_FLOOR = 25           # smallest sample from a stratum, if it has that many texts
AUTHOR_MIN_NOTES = 10        # every AI author with this many notes gets a test text
TRANCHES, TRANCHE_WEEK, TRANCHE_CORPUS = 2, 1500, 1500
POOL_N = 100_000
TOPUP_MIN = 30               # test notes a topic should have before its F1 means much
TOPUP_DRAW = 2.5             # candidates drawn per missing note (the zero-shot pick is often wrong)
EVAL_COLS = ["split", "note_id", "summary_md5", "tweet_id", "creator_type", "lang", "lang_group",
             "classification", "stratum", "weight", "text"]


def allocate(sizes: dict, n: int, floor: int) -> dict:
    """Proportional allocation with a floor per stratum. The largest stratum absorbs the rounding."""
    total = sum(sizes.values())
    alloc = {k: min(size, max(floor, round(n * size / total))) for k, size in sizes.items()}
    biggest = max(sizes, key=sizes.get)
    alloc[biggest] += n - sum(alloc.values())
    if not 0 < alloc[biggest] <= sizes[biggest]:
        raise ValueError(f"cannot fit {n} texts with a floor of {floor} per stratum")
    return alloc


def sqrt_allocate(sizes: dict, n: int) -> dict:
    """Allocation by square root of stratum size, so small years are not drowned out."""
    roots = {k: math.sqrt(size) for k, size in sizes.items()}
    total = sum(roots.values())
    alloc = {k: min(sizes[k], round(n * root / total)) for k, root in roots.items()}
    biggest = max(sizes, key=sizes.get)
    alloc[biggest] += n - sum(alloc.values())
    return alloc


def draw_eval(texts: list[dict], rng: random.Random, n: int = EVAL_N, floor: int = STRATUM_FLOOR) -> list[dict]:
    """Stratified dev and test sample. Each row gains split, stratum and weight."""
    by_stratum = defaultdict(list)
    for t in texts:
        by_stratum[(t["creator_type"], t["lang_group"], t["classification"])].append(t)
    alloc = allocate({k: len(v) for k, v in by_stratum.items()}, n, floor)

    # One text per busy AI author goes in first, so no author is missing from the test split.
    by_author = defaultdict(list)
    for t in texts:
        if t["creator_type"] == "AI":
            by_author[t["author_participant_id"]].append(t)
    forced = {}
    for author in sorted(by_author):
        if len(by_author[author]) >= AUTHOR_MIN_NOTES:
            pick = rng.choice(by_author[author])
            forced[pick["summary_md5"]] = pick

    out = []
    for key in sorted(by_stratum):
        rows = by_stratum[key]
        must = [t for t in rows if t["summary_md5"] in forced]
        rest = [t for t in rows if t["summary_md5"] not in forced]
        picked = rng.sample(rest, max(0, alloc[key] - len(must)))
        rng.shuffle(picked)
        n_dev = round(DEV_SHARE * (len(must) + len(picked)))
        weight = len(rows) / (len(must) + len(picked))
        for i, t in enumerate(picked + must):  # forced texts sit at the end, so they land in test
            out.append({**t, "split": "dev" if i < n_dev else "test",
                        "stratum": "|".join(key), "weight": round(weight, 4)})
    return out


def posts_of(texts: list[dict], notes_by_md5: dict) -> set:
    return {tweet for t in texts for tweet in notes_by_md5[t["summary_md5"]]}


def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def topup(week: Path, seed: int) -> None:
    """Add test notes for topics with fewer than TOPUP_MIN reference labels.

    Candidates are week texts outside both sheets that the e5 zero-shot
    baseline assigns to the thin topic. They join eval_sheet.csv as split
    `test`, stratum `topup`, weight 0: they count for per-topic scores only,
    never for the headline score or for topic shares. train.py holds out
    their posts the next time it runs.
    """
    import numpy as np

    import baselines
    import embed
    from label_claude import consensus, labels_path, read_labels, read_sheet

    labels_dir = week / data.LABELS_DIRNAME
    eval_path = labels_dir / "eval_sheet.csv"
    eval_rows = read_sheet(eval_path)
    if any(r["stratum"] == "topup" for r in eval_rows):
        raise SystemExit("the eval sheet already has top-up rows")
    ref = consensus(*(read_labels(labels_path(eval_path, f"test_{p}")) for p in ("opus", "sonnet", "adj")))
    have = Counter(ref[r["summary_md5"]]["topic"] for r in eval_rows if r["split"] == "test")
    need = {t: TOPUP_MIN - have[t] for t in taxonomy.TOPICS if have[t] < TOPUP_MIN}
    print(f"topics under {TOPUP_MIN} test notes: {need}")
    if not need:
        return

    con = duckdb.connect()
    data.create_week(con, week)
    used = {r["summary_md5"] for r in eval_rows} | {r["summary_md5"] for r in read_sheet(labels_dir / "train_sheet.csv")}
    cols = ["note_id", "summary_md5", "summary", "tweet_id", "creator_type", "classification", "lang"]
    rows = [dict(zip(cols, r)) for r in con.execute(f"""
        SELECT {', '.join(cols)} FROM week
        QUALIFY row_number() OVER (PARTITION BY summary_md5 ORDER BY note_id) = 1 ORDER BY note_id""").fetchall()]
    rows = [r for r in rows if r["summary_md5"] not in used]
    vecs = embed.embed({r["summary_md5"]: data.model_text(r["summary"]) for r in rows}, week)
    guess = baselines.e5_zero_shot(np.vstack([vecs[r["summary_md5"]] for r in rows]), week)
    rng = random.Random(seed + 1)
    added = []
    for topic, missing in need.items():
        found = [r for r, g in zip(rows, guess) if g == topic]
        for r in rng.sample(found, min(len(found), round(missing * TOPUP_DRAW))):
            added.append({**r, "split": "test", "stratum": "topup", "weight": 0, "lang_group": data.lang_group(r["lang"]),
                          "text": data.label_text(r["summary"])})
    write_csv(eval_path, eval_rows + added, EVAL_COLS)
    print(f"added {len(added)} top-up rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=Path, default=data.WEEK_DIR)
    ap.add_argument("--corpus", type=Path, default=data.CORPUS)
    ap.add_argument("--seed", type=int, default=20260714)
    ap.add_argument("--force", action="store_true", help="overwrite existing sheets (labels made for them go stale)")
    ap.add_argument("--topup", action="store_true", help="add test notes for thin topics (after the test split is labeled)")
    args = ap.parse_args()
    if args.topup:
        return topup(args.week, args.seed)
    out_dir = args.week / data.LABELS_DIRNAME
    out_dir.mkdir(exist_ok=True)
    eval_path, train_path, pool_path = out_dir / "eval_sheet.csv", out_dir / "train_sheet.csv", out_dir / "pool.parquet"
    if not args.force and any(p.exists() for p in (eval_path, train_path, pool_path)):
        raise SystemExit(f"sheets already exist in {out_dir}. Pass --force to redraw them.")

    rng = random.Random(args.seed)
    con = duckdb.connect()
    data.create_week(con, args.week)
    cols = ["note_id", "summary_md5", "summary", "tweet_id", "author_participant_id", "creator_type",
            "classification", "lang"]
    notes = [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM week ORDER BY note_id").fetchall()]

    # One row per distinct text (its first note), but remember every post that carries the text.
    notes_by_md5, texts = defaultdict(set), {}
    for n in notes:
        notes_by_md5[n["summary_md5"]].add(n["tweet_id"])
        texts.setdefault(n["summary_md5"], {**n, "lang_group": data.lang_group(n["lang"]),
                                            "text": data.label_text(n["summary"])})
    texts = list(texts.values())

    eval_rows = draw_eval(texts, rng)
    eval_md5 = {t["summary_md5"] for t in eval_rows}
    eval_posts = posts_of(eval_rows, notes_by_md5)

    # Week half of the training sheet: texts with no note on an eval post.
    eligible = [t for t in texts if t["summary_md5"] not in eval_md5 and not (notes_by_md5[t["summary_md5"]] & eval_posts)]
    week_train = rng.sample(eligible, TRANCHES * TRANCHE_WEEK)
    train_rows = [{**t, "tranche": i // TRANCHE_WEEK + 1, "source": "week", "year": 2026}
                  for i, t in enumerate(week_train)]

    # Corpus half and the Track A pool, drawn in SQL with a seeded hash so the draw repeats.
    con.execute("CREATE TABLE eval_posts AS SELECT unnest(?::BIGINT[]) AS tweet_id", [sorted(eval_posts)])
    con.execute("CREATE TABLE taken AS SELECT unnest(?::VARCHAR[]) AS summary_md5",
                [sorted(eval_md5 | {t["summary_md5"] for t in week_train})])
    con.execute(f"""
        CREATE TABLE corpus AS
        SELECT note_id, summary_md5, summary, tweet_id, created_at, creator_type, year(created_at) AS yr,
               md5(note_id::VARCHAR || '{args.seed}') AS draw
        FROM read_parquet('{args.corpus}')
        WHERE note_id NOT IN (SELECT note_id FROM week)
          AND tweet_id NOT IN (SELECT tweet_id FROM eval_posts)
          AND summary_md5 NOT IN (SELECT summary_md5 FROM taken)
        QUALIFY row_number() OVER (PARTITION BY summary_md5 ORDER BY note_id) = 1
    """)
    sizes = {(yr, ct): n for yr, ct, n in con.execute("SELECT yr, creator_type, COUNT(*) FROM corpus GROUP BY ALL").fetchall()}
    alloc = sqrt_allocate(sizes, TRANCHES * TRANCHE_CORPUS)
    corpus_train = []
    for (yr, ct), n in sorted(alloc.items()):
        rows = con.execute("""
            SELECT note_id, summary_md5, summary, tweet_id, creator_type, yr FROM corpus
            WHERE yr = ? AND creator_type = ? ORDER BY draw LIMIT ?
        """, [yr, ct, n]).fetchall()
        corpus_train += [dict(zip(["note_id", "summary_md5", "summary", "tweet_id", "creator_type", "year"], r)) for r in rows]
    rng.shuffle(corpus_train)  # so each tranche holds every year
    train_rows += [{**t, "tranche": i // TRANCHE_CORPUS + 1, "source": "corpus", "text": data.label_text(t["summary"])}
                   for i, t in enumerate(corpus_train)]

    con.execute("CREATE TABLE corpus_train AS SELECT unnest(?::BIGINT[]) AS note_id", [[t["note_id"] for t in corpus_train]])
    con.execute(f"""
        COPY (
            SELECT note_id, summary_md5, summary, tweet_id, created_at, creator_type, 'train' AS role
            FROM corpus WHERE note_id IN (SELECT note_id FROM corpus_train)
            UNION ALL
            (SELECT note_id, summary_md5, summary, tweet_id, created_at, creator_type, 'pool' AS role
             FROM corpus WHERE note_id NOT IN (SELECT note_id FROM corpus_train) ORDER BY draw LIMIT {POOL_N})
        ) TO '{pool_path}' (FORMAT parquet)
    """)

    write_csv(eval_path, sorted(eval_rows, key=lambda t: (t["split"], t["note_id"])), EVAL_COLS)
    write_csv(train_path, sorted(train_rows, key=lambda t: (t["tranche"], t["source"], t["note_id"])),
              ["tranche", "source", "note_id", "summary_md5", "tweet_id", "creator_type", "year", "text"])

    print(f"eval: {dict(Counter(t['split'] for t in eval_rows))}, {len(eval_posts)} posts held out")
    print(f"  by creator_type: {dict(Counter(t['creator_type'] for t in eval_rows))}")
    print(f"  by language group: {dict(Counter(t['lang_group'] for t in eval_rows))}")
    print(f"train: {dict(Counter((t['tranche'], t['source']) for t in train_rows))}")
    print(f"  corpus half by year and creator_type: {dict(sorted(alloc.items()))}")
    print(f"pool: {con.execute(f'SELECT role, COUNT(*) FROM read_parquet(\"{pool_path}\") GROUP BY 1').fetchall()}")


if __name__ == "__main__":
    main()
