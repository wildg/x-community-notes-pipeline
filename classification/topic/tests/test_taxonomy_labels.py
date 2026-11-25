import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import taxonomy  # noqa: E402
import weak_labels  # noqa: E402
from label_claude import BadAnswer, add_hints, build_prompt, consensus, parse_labels  # noqa: E402


def entry(n, topic="sports", **kw):
    return {"n": n, "topic": topic, "secondary": None, "subtopic": None,
            "synthetic_media": False, "conspiracy": False, "sure": True, **kw}


class TestTaxonomy(unittest.TestCase):
    def test_thirteen_unique_codes_with_two_fallbacks(self):
        self.assertEqual(len(taxonomy.TOPICS), 13)
        self.assertEqual(len(set(taxonomy.TOPICS)), 13)
        self.assertEqual(taxonomy.FALLBACK, (taxonomy.OTHER, taxonomy.UNCLEAR))

    def test_subtopics_only_under_war(self):
        self.assertEqual(list(taxonomy.SUBTOPICS), [taxonomy.WAR])
        self.assertIn("iran", taxonomy.SUBTOPICS[taxonomy.WAR])

    def test_codebook_names_every_code(self):
        text = taxonomy.codebook()
        for code in (*taxonomy.TOPICS, *taxonomy.SUBTOPICS[taxonomy.WAR], *taxonomy.FLAGS):
            self.assertIn(code, text)

    def test_schema_matches_taxonomy(self):
        item = taxonomy.label_schema()["properties"]["labels"]["items"]
        self.assertEqual(item["properties"]["topic"]["enum"], list(taxonomy.TOPICS))
        self.assertTrue(set(taxonomy.FLAGS) <= set(item["required"]))

    def test_dim_rows(self):
        rows = taxonomy.dim_rows()
        self.assertEqual([r["topic_code"] for r in rows], list(taxonomy.TOPICS))
        self.assertTrue(all(r["taxonomy_version"] == taxonomy.VERSION for r in rows))

    def test_lexicon_topics_are_real_and_never_fallbacks(self):
        topics = set(json.loads(weak_labels.PATH.read_text(encoding="utf-8"))["topics"])
        self.assertTrue(topics <= set(taxonomy.TOPICS))
        self.assertFalse(topics & set(taxonomy.FALLBACK))


class TestParseLabels(unittest.TestCase):
    def test_returns_labels_in_note_order(self):
        out = parse_labels({"labels": [entry(2, "sports"), entry(1, "health_medicine")]}, 2)
        self.assertEqual([x["topic"] for x in out], ["health_medicine", "sports"])

    def test_accepts_a_json_string(self):
        self.assertEqual(parse_labels(json.dumps({"labels": [entry(1)]}), 1)[0]["topic"], "sports")

    def test_rejects_a_missing_note(self):
        with self.assertRaises(BadAnswer):
            parse_labels({"labels": [entry(1)]}, 2)

    def test_rejects_an_extra_or_shifted_note(self):
        with self.assertRaises(BadAnswer):
            parse_labels({"labels": [entry(2), entry(3)]}, 2)

    def test_rejects_a_note_answered_twice(self):
        with self.assertRaises(BadAnswer):
            parse_labels({"labels": [entry(1), entry(1)]}, 2)

    def test_rejects_an_unknown_topic(self):
        with self.assertRaises(BadAnswer):
            parse_labels({"labels": [entry(1, "weather")]}, 1)

    def test_rejects_text_that_is_not_json(self):
        with self.assertRaises(BadAnswer):
            parse_labels("I cannot label these notes.", 1)

    def test_secondary_equal_to_topic_is_dropped(self):
        self.assertIsNone(parse_labels({"labels": [entry(1, secondary="sports")]}, 1)[0]["secondary"])

    def test_subtopic_needs_war(self):
        self.assertIsNone(parse_labels({"labels": [entry(1, subtopic="iran")]}, 1)[0]["subtopic"])

    def test_war_as_secondary_keeps_subtopic(self):
        out = parse_labels({"labels": [entry(1, "politics_government", secondary=taxonomy.WAR, subtopic="iran")]}, 1)
        self.assertEqual(out[0]["subtopic"], "iran")

    def test_war_without_subtopic_gets_other(self):
        self.assertEqual(parse_labels({"labels": [entry(1, taxonomy.WAR)]}, 1)[0]["subtopic"], "other")


class TestConsensus(unittest.TestCase):
    def test_agreement_adjudication_and_unresolved(self):
        first = {"a": {"topic": "sports"}, "b": {"topic": "sports"}, "c": {"topic": "sports"}}
        second = {"a": {"topic": "sports"}, "b": {"topic": "other"}, "c": {"topic": "other"}}
        out = consensus(first, second, {"b": {"topic": "unclear"}})
        self.assertEqual((out["a"]["topic"], out["a"]["source"]), ("sports", "agreed"))
        self.assertEqual((out["b"]["topic"], out["b"]["source"]), ("unclear", "adjudicated"))
        self.assertEqual(out["c"]["source"], "unresolved")

    def test_text_missing_from_one_pass_is_left_out(self):
        self.assertEqual(consensus({"a": {"topic": "sports"}}, {}, {}), {})

    def test_hints_only_where_passes_disagree(self):
        rows = [{"summary_md5": "a", "text": "x"}, {"summary_md5": "b", "text": "y"}]
        first = {"a": {"topic": "sports"}, "b": {"topic": "sports"}}
        second = {"a": {"topic": "sports"}, "b": {"topic": "other"}}
        out = add_hints(rows, first, second, random.Random(0))
        self.assertEqual([r["summary_md5"] for r in out], ["b"])
        self.assertEqual(set(out[0]["hint"].split(" / ")), {"sports", "other"})

    def test_prompt_numbers_notes_from_one(self):
        prompt = build_prompt(["first", "second"])
        self.assertIn("[1] first", prompt)
        self.assertIn("[2] second", prompt)


class TestWeakLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = weak_labels.Lexicon()

    def label(self, text):
        return self.lex.label(text, len(text))

    def test_strong_term_alone_is_enough(self):
        self.assertEqual(self.label("He scored twice in the World Cup opener against a much stronger side."), "sports")

    def test_one_plain_term_is_not_enough(self):
        self.assertIsNone(self.label("The referee was seen leaving the building early on Tuesday afternoon."))

    def test_two_topics_in_conflict_give_no_label(self):
        self.assertIsNone(self.label("The vaccine mandate was debated in parliament for a full week."))

    def test_scams_win_over_other_topics(self):
        self.assertEqual(self.label("This giveaway is a scam that uses Taylor Swift and a fake album launch."),
                         "scams_spam_ads")

    def test_word_end_marker(self):
        self.assertEqual(self.lex.scores("A warning about warm weather."), {})
        self.assertIn(taxonomy.WAR, self.lex.scores("The war goes on."))

    def test_prefix_match(self):
        self.assertIn("health_medicine", self.lex.scores("Vaccines are tested for years."))

    def test_japanese_terms_match_anywhere(self):
        self.assertEqual(self.label("この投稿は詐欺です。リンクを開かないでください。フィッシングサイトに誘導されます。"), "scams_spam_ads")

    def test_no_note_needed_is_unclear(self):
        self.assertEqual(self.label("NNN. The post is an opinion and it does not make a claim."), taxonomy.UNCLEAR)

    def test_very_short_text_without_terms_is_unclear(self):
        self.assertEqual(self.label("Old picture."), taxonomy.UNCLEAR)

    def test_never_returns_other(self):
        self.assertIsNone(self.label("The recipe in the post uses twice the butter the original cookbook calls for."))


if __name__ == "__main__":
    unittest.main()
