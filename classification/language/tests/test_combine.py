import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from combine import SHORT_LEN, UND, combine  # noqa: E402
from detect import normalize  # noqa: E402

LINGUA = frozenset({"en", "es", "pt", "fr", "fa", "ar", "fi", "tn"})
LONG = SHORT_LEN + 10
SHORT = SHORT_LEN - 10


class TestCombine(unittest.TestCase):
    def test_too_short(self):
        self.assertEqual(combine(5, ("en", 0.9), ("en", 0.9), ("en", 0.9), LINGUA),
                         (UND, 0.0, False, "too_short"))

    def test_agree(self):
        self.assertEqual(combine(LONG, ("es", 0.8), ("es", 0.95), ("pt", 0.6), LINGUA),
                         ("es", 0.8, True, "agree"))

    def test_fasttext_only(self):
        self.assertEqual(combine(LONG, ("fa", 0.4), ("ckb", 0.7), ("fa", 0.9), LINGUA),
                         ("ckb", 0.7, False, "fasttext_only"))

    def test_fasttext_only_needs_confidence(self):
        lang, _, _, reason = combine(LONG, ("fa", 0.4), ("ckb", 0.3), ("fa", 0.9), LINGUA)
        self.assertEqual((lang, reason), ("fa", "majority"))

    def test_majority_with_fasttext(self):
        self.assertEqual(combine(LONG, ("pt", 0.5), ("es", 0.6), ("es", 0.9), LINGUA),
                         ("es", 0.6, True, "majority"))

    def test_majority_with_lingua_long_text(self):
        self.assertEqual(combine(LONG, ("pt", 0.5), ("es", 0.9), ("pt", 0.9), LINGUA, threshold=0.6),
                         ("pt", 0.5, True, "majority"))

    def test_majority_with_lingua_short_text_weak_fasttext(self):
        self.assertEqual(combine(SHORT, ("pt", 0.5), ("es", 0.4), ("pt", 0.9), LINGUA, threshold=0.6),
                         ("pt", 0.5, True, "majority"))

    def test_short_text_confident_fasttext_beats_lingua_langdetect(self):
        # "NNN on a question": lingua and langdetect both say French, fastText says English.
        self.assertEqual(combine(SHORT, ("fr", 0.2), ("en", 0.96), ("fr", 1.0), LINGUA, threshold=0.6),
                         ("en", 0.96, False, "fasttext_conf"))

    def test_fasttext_conf(self):
        self.assertEqual(combine(LONG, ("tn", 0.3), ("en", 0.8), ("fi", 0.9), LINGUA, threshold=0.6),
                         ("en", 0.8, False, "fasttext_conf"))

    def test_disagree_low_conf(self):
        self.assertEqual(combine(LONG, ("tn", 0.3), ("en", 0.5), ("fi", 0.9), LINGUA, threshold=0.6),
                         (UND, 0.0, False, "disagree_low_conf"))

    def test_no_answers(self):
        self.assertEqual(combine(LONG, (None, 0.0), (None, 0.0), (None, 0.0), LINGUA),
                         (UND, 0.0, False, "disagree_low_conf"))

    def test_both_none_is_not_agreement(self):
        _, _, _, reason = combine(LONG, (None, 0.0), (None, 0.0), ("en", 0.9), LINGUA)
        self.assertNotEqual(reason, "agree")


class TestNormalize(unittest.TestCase):
    def test_case_and_aliases(self):
        self.assertEqual([normalize(c) for c in ("EN", "nb", "zh-cn", "iw", None)], ["en", "no", "zh", "he", None])

    def test_bcs_macrolanguage(self):
        self.assertEqual({normalize(c) for c in ("hr", "sr", "bs", "sh")}, {"hbs"})


if __name__ == "__main__":
    unittest.main()
