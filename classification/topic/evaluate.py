"""Score both tracks and the baselines on the test split, then pick the model.

Usage:
    .venv/bin/python classification/topic/evaluate.py          # add --nli for the NLI baseline

No person labels anything. The reference labels come from two Claude models
that label each note independently, with a third settling disagreements
(label_claude.consensus). Cohen's kappa between the two passes stands in for
inter-coder agreement.

Writes <week>/topic_labels/topic_eval.json and models/selected.json.
"""

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np

import baselines
import data
import embed
import metrics
import model
import taxonomy
from label_claude import consensus, labels_path, read_labels, read_sheet

GATE_MACRO_F1 = 0.75
GATE_GROUP_GAP = 0.05
TIE_MARGIN = 0.02      # tracks this close count as tied, and the simpler Track A wins
TOPUP = "topup"
LABELS = list(taxonomy.TOPICS)


def reference(sheet: Path, split: str) -> tuple[list[dict], dict]:
    """Sheet rows of one split that have a reference label, and the labels by summary_md5."""
    first, second, adj = (read_labels(labels_path(sheet, f"{split}_{p}")) for p in ("opus", "sonnet", "adj"))
    ref = consensus(first, second, adj)
    rows = [r for r in read_sheet(sheet, {"split": split}) if r["summary_md5"] in ref]
    unresolved = [r for r in rows if ref[r["summary_md5"]]["source"] == "unresolved"]
    if unresolved:
        raise SystemExit(f"{len(unresolved)} {split} notes have two different labels and no adjudication. "
                         f"Run label_claude.py --adjudicate {split}_opus {split}_sonnet --name {split}_adj first.")
    return rows, ref


def agreement(sheet: Path, split: str, rows: list[dict]) -> dict:
    first, second, adj = (read_labels(labels_path(sheet, f"{split}_{p}")) for p in ("opus", "sonnet", "adj"))
    md5s = [r["summary_md5"] for r in rows]
    a, b = [first[m]["topic"] for m in md5s], [second[m]["topic"] for m in md5s]
    differ = [m for m in md5s if first[m]["topic"] != second[m]["topic"]]
    sided = Counter("first" if adj[m]["topic"] == first[m]["topic"] else
                    "second" if adj[m]["topic"] == second[m]["topic"] else "third topic"
                    for m in differ if m in adj)
    return {
        "n": len(md5s),
        "labelers": sorted({rec["model_id"] for labels in (first, second) for rec in labels.values()}),
        "adjudicator": sorted({rec["model_id"] for rec in adj.values()}),
        "kappa_primary_topic": round(metrics.cohen_kappa(a, b), 4),
        "raw_agreement": round(sum(x == y for x, y in zip(a, b)) / len(md5s), 4),
        **{f"kappa_{flag}": round(metrics.cohen_kappa([first[m][flag] for m in md5s],
                                                      [second[m][flag] for m in md5s]), 4) for flag in taxonomy.FLAGS},
        "adjudicated": len(differ),
        "adjudicator_sided_with": dict(sided),
        "refused": sum(labels[m]["status"] != "ok" for labels in (first, second) for m in md5s),
    }


def packing_check(sheet: Path) -> dict | None:
    """Do notes get the same label in a batch of 5 as in a batch of 50?

    The control is a second batch-of-50 run by the same model in a new order.
    It shows how much labels move between two runs with no change in packing.
    """
    small, big, rerun = (read_labels(labels_path(sheet, p)) for p in ("dev_pack5", "dev_sonnet", "dev_sonnet_repeat"))
    shared = [m for m in small if m in big]
    if not shared:
        return None
    same = sum(small[m]["topic"] == big[m]["topic"] for m in shared) / len(shared)
    out = {"n": len(shared), "same_topic_batch5_vs_batch50": round(same, 4), "target": 0.90, "passed": same >= 0.90}
    if all(m in rerun for m in shared):
        out["control_same_topic_batch50_rerun"] = round(sum(rerun[m]["topic"] == big[m]["topic"] for m in shared) / len(shared), 4)
    return out


def single_labeler_scores(sheet: Path, rows: list[dict], ref: dict) -> dict:
    """Each labeling pass scored against the reference it helped build. A ceiling for any classifier here."""
    gold = [ref[r["summary_md5"]]["topic"] for r in rows]
    out = {}
    for name in ("opus", "sonnet"):
        labels = read_labels(labels_path(sheet, f"test_{name}"))
        out[f"test_{name}"] = metrics.score(gold, [labels[r["summary_md5"]]["topic"] for r in rows], LABELS)
    return out


def subset_scores(rows: list[dict], gold: list[str], pred: list[str], key: str) -> dict:
    out = {}
    for value in sorted({r[key] for r in rows}):
        keep = [i for i, r in enumerate(rows) if r[key] == value]
        out[value] = metrics.score([gold[i] for i in keep], [pred[i] for i in keep], LABELS)
    return out


def evaluate_system(pred: dict, dev: tuple, test: tuple, topup: tuple) -> dict:
    """All scores for one system. Each of dev/test/topup is (rows, gold labels by md5)."""
    def lists(rows, ref):
        return [ref[r["summary_md5"]]["topic"] for r in rows], [pred[r["summary_md5"]] for r in rows]

    rows, ref = test
    gold, guess = lists(rows, ref)
    agreed = [i for i, r in enumerate(rows) if ref[r["summary_md5"]]["source"] == "agreed"]
    creator = [r["creator_type"] for r in rows]
    all_rows, all_ref = rows + topup[0], {**ref, **topup[1]}
    gold_all, guess_all = lists(all_rows, all_ref)
    return {
        "dev": metrics.score(*lists(*dev), LABELS),
        "test": metrics.score(gold, guess, LABELS),
        "test_agreed_only": metrics.score([gold[i] for i in agreed], [guess[i] for i in agreed], LABELS),
        "test_bootstrap": metrics.bootstrap(gold, guess, LABELS, groups=creator),
        "test_by_creator_type": subset_scores(rows, gold, guess, "creator_type"),
        "test_by_lang_group": subset_scores(rows, gold, guess, "lang_group"),
        "per_topic": metrics.per_class(metrics.confusion(gold, guess, LABELS), LABELS),
        "per_topic_with_topup": metrics.per_class(metrics.confusion(gold_all, guess_all, LABELS), LABELS),
    }


def extras(predictions: list[dict], rows: list[dict], ref: dict) -> dict:
    """Scores for the secondary topic, the flags and the war subtopic of one model."""
    out = {}
    for flag in taxonomy.FLAGS:
        pairs = [(ref[r["summary_md5"]][flag], p[flag]) for r, p in zip(rows, predictions) if p[flag] is not None]
        if pairs:
            tp = sum(g and p for g, p in pairs)
            gold_pos, pred_pos = sum(g for g, _ in pairs), sum(p for _, p in pairs)
            out[flag] = {"gold_positives": gold_pos, "predicted_positives": pred_pos,
                         "precision": round(tp / pred_pos, 4) if pred_pos else None,
                         "recall": round(tp / gold_pos, 4) if gold_pos else None,
                         "f1": round(2 * tp / (gold_pos + pred_pos), 4) if gold_pos + pred_pos else None}
    with_second = [(ref[r["summary_md5"]], p) for r, p in zip(rows, predictions) if p["secondary_topic"]]
    if with_second:
        hits = sum(p["secondary_topic"] in (g["topic"], g["secondary"]) for g, p in with_second)
        out["secondary_topic"] = {"predicted": len(with_second), "matches_gold_primary_or_secondary": round(hits / len(with_second), 4)}
    war = [(ref[r["summary_md5"]], p) for r, p in zip(rows, predictions)
           if p["subtopic"] and ref[r["summary_md5"]]["subtopic"]]
    if war:
        out["subtopic"] = {"n": len(war), "accuracy": round(sum(g["subtopic"] == p["subtopic"] for g, p in war) / len(war), 4)}
    return out


def by_confidence(gold: list[str], predictions: list[dict]) -> dict:
    """Accuracy on the notes the model is sure about. Shows what a confidence filter buys."""
    out = {}
    for floor in (0.0, 0.5, 0.7, 0.9):
        keep = [i for i, p in enumerate(predictions) if p["topic_confidence"] >= floor]
        hits = sum(gold[i] == predictions[i]["topic"] for i in keep)
        out[f">={floor}"] = {"share_of_notes": round(len(keep) / len(gold), 4),
                             "accuracy": round(hits / len(keep), 4) if keep else None}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=Path, default=data.WEEK_DIR)
    ap.add_argument("--nli", action="store_true", help="also run the mDeBERTa zero-shot NLI baseline (slow)")
    args = ap.parse_args()
    labels_dir = args.week / data.LABELS_DIRNAME
    sheet = labels_dir / "eval_sheet.csv"

    dev_rows, dev_ref = reference(sheet, "dev")
    test_all, test_ref = reference(sheet, "test")
    test_rows = [r for r in test_all if r["stratum"] != TOPUP]
    topup_rows = [r for r in test_all if r["stratum"] == TOPUP]
    every = dev_rows + test_all

    # The classifier reads the note as classify.py would: the full text from the week table.
    con = duckdb.connect()
    data.create_week(con, args.week)
    summaries = dict(con.execute("SELECT summary_md5, any_value(summary) FROM week GROUP BY 1").fetchall())
    texts = {r["summary_md5"]: data.model_text(summaries[r["summary_md5"]]) for r in every}
    vecs = embed.embed(texts, args.week)
    x = np.vstack([vecs[r["summary_md5"]] for r in every])
    md5s = [r["summary_md5"] for r in every]

    systems, full = {}, {}
    for name in ("track_a", "track_b"):
        if (model.MODELS_DIR / f"{name}.json").exists():
            m = model.load(name)
            full[name] = (m, model.predict(m, x))
            systems[name] = {md5: p["topic"] for md5, p in zip(md5s, full[name][1])}
    if not systems:
        raise SystemExit("no trained model in models/. Run train.py first.")
    majority = Counter(r["topic"] for r in dev_ref.values()).most_common(1)[0][0]
    systems["baseline_majority"] = {md5: majority for md5 in md5s}
    systems["baseline_e5_zero_shot"] = dict(zip(md5s, baselines.e5_zero_shot(x, args.week)))
    if args.nli:
        systems["baseline_nli_zero_shot"] = baselines.nli_zero_shot(texts, labels_dir / "baseline_nli.json")

    dev, test, topup = (dev_rows, dev_ref), (test_rows, test_ref), (topup_rows, test_ref)
    results = {name: evaluate_system(pred, dev, test, topup) for name, pred in systems.items()}

    # Pick the model. The test split decides (master doc 4.3): the tracks are the only two candidates.
    f1 = {name: results[name]["test"]["macro_f1"] for name in full}
    if len(f1) == 2 and f1["track_b"] - f1["track_a"] <= TIE_MARGIN:
        selected, why = "track_a", f"Track B leads by {TIE_MARGIN:.2f} or less, so the simpler Track A wins."
    else:
        selected = max(f1, key=f1.get)
        why = "Higher test macro-F1."
    best = results[selected]
    gap = best["test_bootstrap"].get("gap", {})
    beats = {name: bool(f1[selected] > results[name]["test"]["macro_f1"]) for name in systems if name.startswith("baseline")}
    gate = {
        "macro_f1": f1[selected], "macro_f1_min": GATE_MACRO_F1,
        "ai_minus_human_macro_f1": gap.get("macro_f1_gap"), "group_gap_max": GATE_GROUP_GAP,
        "beats_baselines": beats,
    }
    gate["passed"] = bool(f1[selected] >= GATE_MACRO_F1 and abs(gap.get("macro_f1_gap", 0)) <= GATE_GROUP_GAP
                          and all(beats.values()))

    selected_model, selected_pred = full[selected]
    n_dev = len(dev_rows)
    test_idx = [n_dev + i for i, r in enumerate(test_all) if r["stratum"] != TOPUP]
    gold = [test_ref[r["summary_md5"]]["topic"] for r in test_rows]
    guess = [systems[selected][r["summary_md5"]] for r in test_rows]
    weights = [float(r["weight"]) for r in test_rows]

    out = {
        "evaluated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "taxonomy_version": taxonomy.VERSION, "taxonomy_status": taxonomy.STATUS, "codebook_id": taxonomy.CODEBOOK_ID,
        "embedding_model": embed.model_tag(),
        "reference_labels": "Two Claude models label each note independently. A third settles disagreements. "
                            "Model-labeled, not human.",
        "labeler_agreement": {"dev": agreement(sheet, "dev", dev_rows), "test": agreement(sheet, "test", test_rows)},
        "packing_check": packing_check(sheet),
        "single_labeler_vs_reference": single_labeler_scores(sheet, test_rows, test_ref),
        "reference_topic_counts": {
            "dev": dict(Counter(dev_ref[r["summary_md5"]]["topic"] for r in dev_rows).most_common()),
            "test": dict(Counter(gold).most_common()),
            "test_topup": dict(Counter(test_ref[r["summary_md5"]]["topic"] for r in topup_rows).most_common()),
        },
        "selection": {"selected": selected, "why": why, "test_macro_f1": f1, "gate": gate},
        "systems": results,
        "selected_extras": extras([selected_pred[i] for i in test_idx], test_rows, test_ref),
        "selected_by_confidence": by_confidence(gold, [selected_pred[i] for i in test_idx]),
        "selected_confusion": {
            "labels": LABELS, "rows": "reference topic", "columns": "predicted topic",
            "counts": metrics.confusion(gold, guess, LABELS).astype(int).tolist(),
            "weighted": np.round(metrics.confusion(gold, guess, LABELS, weights), 2).tolist(),
        },
        "model_cards": {name: m["card"] for name, (m, _) in full.items()},
        "caveats": [
            "The reference labels are model-made. A score here means agreement with Claude's reading of the codebook, "
            "not with human coders.",
            "Claude wrote both the reference labels and Track B's training labels, so the comparison favors Track B.",
            "The test split is one week (2026-07-14 to 07-20). Scores on other periods may differ.",
            "Top-up notes were picked by the zero-shot baseline, so per_topic_with_topup leans toward easy notes.",
            "The taxonomy is " + taxonomy.STATUS + ".",
        ],
    }
    (labels_dir / "topic_eval.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (model.MODELS_DIR / "selected.json").write_text(json.dumps({
        "selected": selected, "why": why, "test_macro_f1": f1, "gate_passed": gate["passed"],
        "evaluated_on": str(args.week.relative_to(data.REPO)) if args.week.is_relative_to(data.REPO) else str(args.week),
        "evaluated_at": out["evaluated_at"], "taxonomy_version": taxonomy.VERSION,
    }, indent=2) + "\n", encoding="utf-8")

    print(f"kappa (test): {out['labeler_agreement']['test']['kappa_primary_topic']}")
    for name, r in results.items():
        print(f"  {name:24s} test macro-F1 {r['test']['macro_f1']:.3f}  acc {r['test']['accuracy']:.3f}  "
              f"agreed-only {r['test_agreed_only']['macro_f1']:.3f}  by creator {r['test_by_creator_type']}")
    print(f"selected: {selected} ({why})  gate: {gate}")


if __name__ == "__main__":
    main()
