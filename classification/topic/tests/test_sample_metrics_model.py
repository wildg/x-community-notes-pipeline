import random
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import data  # noqa: E402
import metrics  # noqa: E402
import model  # noqa: E402
import sample  # noqa: E402
import taxonomy  # noqa: E402


def fake_texts(n=600):
    rng = random.Random(1)
    out = []
    for i in range(n):
        ai = i % 3 == 0
        out.append({"summary_md5": f"m{i}", "creator_type": "AI" if ai else "Human",
                    "author_participant_id": f"bot{i % 4}" if ai else f"h{i}",
                    "lang_group": rng.choice(["en", "en", "major", "other"]),
                    "classification": "MISINFORMED" if ai or i % 5 else "NOT_MISLEADING"})
    return out


class TestSample(unittest.TestCase):
    def test_allocate_hits_total_and_floor(self):
        alloc = sample.allocate({"big": 9000, "mid": 900, "small": 100, "tiny": 5}, 1000, 25)
        self.assertEqual(sum(alloc.values()), 1000)
        self.assertEqual(alloc["small"], 25)
        self.assertEqual(alloc["tiny"], 5)

    def test_allocate_refuses_a_floor_that_cannot_fit(self):
        with self.assertRaises(ValueError):
            sample.allocate({"a": 100, "b": 100, "c": 100}, 50, 25)

    def test_sqrt_allocate_lifts_small_strata(self):
        alloc = sample.sqrt_allocate({"big": 1_000_000, "small": 10_000}, 1100)
        self.assertEqual(sum(alloc.values()), 1100)
        self.assertGreater(alloc["small"], 1100 * 10_000 / 1_010_000 * 5)

    def test_eval_draw_is_repeatable_and_sized(self):
        first = sample.draw_eval(fake_texts(), random.Random(7), n=200, floor=5)
        again = sample.draw_eval(fake_texts(), random.Random(7), n=200, floor=5)
        self.assertEqual([t["summary_md5"] for t in first], [t["summary_md5"] for t in again])
        self.assertEqual(len(first), 200)
        self.assertEqual(len({t["summary_md5"] for t in first}), 200)
        self.assertAlmostEqual(sum(t["split"] == "dev" for t in first), 40, delta=4)  # rounded per stratum

    def test_every_busy_ai_author_is_in_test(self):
        picked = sample.draw_eval(fake_texts(), random.Random(7), n=200, floor=5)
        authors = {t["author_participant_id"] for t in picked if t["split"] == "test" and t["creator_type"] == "AI"}
        self.assertEqual(authors, {"bot0", "bot1", "bot2", "bot3"})

    def test_held_out_blocks_every_text_on_an_eval_post(self):
        con = duckdb.connect()
        con.execute("""CREATE TABLE week AS SELECT * FROM (VALUES
            (1, 'eval', 100), (2, 'sibling', 100), (3, 'sibling', 200), (4, 'free', 300)
        ) t(note_id, summary_md5, tweet_id)""")
        posts, texts = data.held_out(con, ["eval"])
        self.assertEqual(posts, {100})
        self.assertEqual(texts, {"eval", "sibling"})


class TestMetrics(unittest.TestCase):
    def test_kappa_perfect_and_chance(self):
        self.assertEqual(metrics.cohen_kappa(["a", "b", "a"], ["a", "b", "a"]), 1.0)
        self.assertAlmostEqual(metrics.cohen_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]), 0.0)

    def test_kappa_known_value(self):
        a = ["y"] * 25 + ["n"] * 25
        b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
        self.assertAlmostEqual(metrics.cohen_kappa(a, b), 0.4)

    def test_macro_f1_skips_labels_without_true_notes(self):
        m = metrics.confusion(["a", "a", "b", "b"], ["a", "b", "b", "b"], ["a", "b", "c"])
        self.assertAlmostEqual(metrics.macro_f1(m), (2 / 3 + 0.8) / 2)

    def test_per_class(self):
        m = metrics.confusion(["a", "a", "b"], ["a", "b", "b"], ["a", "b"])
        self.assertEqual(metrics.per_class(m, ["a", "b"])["a"], {"precision": 1.0, "recall": 0.5, "f1": 0.6667, "support": 2.0})

    def test_weighted_confusion(self):
        m = metrics.confusion(["a", "b"], ["a", "a"], ["a", "b"], weights=[2.0, 3.0])
        self.assertEqual(m.tolist(), [[2.0, 0.0], [3.0, 0.0]])

    def test_corrected_shares_recover_the_truth(self):
        matrix = np.array([[80, 20, 0], [10, 85, 5], [0, 10, 90]], dtype=float)
        truth = np.array([0.5, 0.3, 0.2])
        predicted = truth @ (matrix / matrix.sum(axis=1, keepdims=True)) * 1000
        np.testing.assert_allclose(metrics.corrected_shares(predicted, matrix), truth, atol=1e-6)

    def test_corrected_shares_with_an_empty_true_row(self):
        matrix = np.array([[9, 1, 0], [1, 9, 0], [0, 0, 0]], dtype=float)
        out = metrics.corrected_shares(np.array([50.0, 50.0, 0.0]), matrix)
        self.assertAlmostEqual(float(out.sum()), 1.0)

    def test_bootstrap_reports_group_gap(self):
        gold = ["a", "b"] * 50
        pred = ["a", "b"] * 25 + ["b", "b"] * 25
        out = metrics.bootstrap(gold, pred, ["a", "b"], groups=["AI"] * 50 + ["Human"] * 50, reps=50)
        self.assertGreater(out["gap"]["macro_f1_gap"], 0.3)
        self.assertEqual(out["gap"]["groups"], "AI minus Human")


def toy_model(with_heads=True):
    topics = ("sports", "war_geopolitics", "unclear")
    heads = {"topic": {"classes": list(topics), "coef": np.eye(3, dtype=np.float32) * 4, "intercept": np.zeros(3, np.float32)}}
    if with_heads:
        heads["subtopic"] = {"classes": ["iran", "other"], "coef": np.array([[1, -1, 0], [-1, 1, 0]], np.float32),
                             "intercept": np.zeros(2, np.float32)}
        heads["synthetic_media"] = {"classes": ["0", "1"], "coef": np.array([[0, 0, -3], [0, 0, 3]], np.float32),
                                    "intercept": np.array([1, -1], np.float32)}
    return {"name": "toy", "card": {}, "heads": heads}


class TestModel(unittest.TestCase):
    def test_proba_follows_the_taxonomy_order(self):
        p = model.proba(toy_model()["heads"]["topic"], np.array([[1.0, 0, 0]], np.float32), taxonomy.TOPICS)
        self.assertEqual(p.shape, (1, 13))
        self.assertEqual(taxonomy.TOPICS[int(p.argmax())], "sports")
        self.assertAlmostEqual(float(p.sum()), 1.0, places=5)
        self.assertEqual(float(p[0, taxonomy.TOPICS.index("other")]), 0.0)

    def test_predict_topic_secondary_and_subtopic(self):
        x = np.array([[1.0, 0, 0], [0.5, 0.45, 0], [0, 1.0, 0]], np.float32)
        out = model.predict(toy_model(), x)
        self.assertEqual(out[0]["topic"], "sports")
        self.assertIsNone(out[0]["secondary_topic"])
        self.assertIsNone(out[0]["subtopic"])
        self.assertEqual(out[1]["secondary_topic"], "war_geopolitics")
        self.assertEqual(out[1]["subtopic"], "iran")
        self.assertEqual(out[2]["topic"], "war_geopolitics")
        self.assertEqual(out[2]["subtopic"], "other")

    def test_flags_are_none_without_a_head(self):
        out = model.predict(toy_model(with_heads=False), np.array([[0, 0, 1.0]], np.float32))
        self.assertEqual(out[0]["topic"], "unclear")
        self.assertIsNone(out[0]["synthetic_media"])
        self.assertIsNone(out[0]["conspiracy"])

    def test_flag_head(self):
        out = model.predict(toy_model(), np.array([[0, 0, 1.0], [1.0, 0, 0]], np.float32))
        self.assertTrue(out[0]["synthetic_media"])
        self.assertFalse(out[1]["synthetic_media"])

    def test_save_and_load_round_trip(self):
        m = toy_model()
        with tempfile.TemporaryDirectory() as tmp:
            model.save("toy", m["heads"], {"track": "toy"}, Path(tmp))
            back = model.load("toy", Path(tmp))
        self.assertEqual(back["card"]["track"], "toy")
        self.assertEqual(back["heads"]["topic"]["classes"], m["heads"]["topic"]["classes"])
        np.testing.assert_array_equal(back["heads"]["topic"]["coef"], m["heads"]["topic"]["coef"])

    def test_binary_head_matches_scikit_learn(self):
        rng = np.random.default_rng(0)
        x = rng.normal(size=(200, 5)).astype(np.float32)
        y = np.where(x[:, 0] + 0.3 * rng.normal(size=200) > 0, "1", "0")
        head = model.fit_head(x, y, np.arange(200))
        ours = model.proba(head, x)[:, head["classes"].index("1")]
        theirs = model._fit(x, y, head["C"]).predict_proba(x)[:, 1]
        np.testing.assert_allclose(ours, theirs, atol=1e-4)


if __name__ == "__main__":
    unittest.main()
