import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from combine import MIN_LEN, UND, combine  # noqa: E402
from detect import normalize  # noqa: E402

LONG = 60
SHORT = MIN_LEN + 5


class TestCombine(unittest.TestCase):
    def test_too_short(self):
        self.assertEqual(combine(MIN_LEN - 1, ("en", 0.9), ("en", 0.9), ("en", 0.9)),
                         (UND, 0.0, False, "too_short"))

    def test_min_len_is_long_enough(self):
        _, _, _, reason = combine(MIN_LEN, ("en", 0.9), ("en", 0.9), ("en", 0.9))
        self.assertEqual(reason, "agree")

    def test_agree(self):
        self.assertEqual(combine(LONG, ("es", 0.8), ("es", 0.95), ("pt", 0.6)),
                         ("es", 0.8, True, "agree"))

    def test_majority_with_fasttext(self):
        self.assertEqual(combine(LONG, ("pt", 0.5), ("es", 0.6), ("es", 0.9)),
                         ("es", 0.6, True, "majority"))

    def test_majority_with_lingua(self):
        self.assertEqual(combine(LONG, ("pt", 0.5), ("es", 0.9), ("pt", 0.9)),
                         ("pt", 0.5, True, "majority"))

    def test_majority_with_lingua_beats_confident_fasttext_on_short_text(self):
        # Two votes win even on a short note where fastText is sure.
        self.assertEqual(combine(SHORT, ("fr", 0.2), ("en", 0.96), ("fr", 1.0)),
                         ("fr", 0.2, True, "majority"))

    def test_no_majority(self):
        self.assertEqual(combine(LONG, ("tn", 0.3), ("en", 0.99), ("fi", 0.9)),
                         (UND, 0.0, False, "no_majority"))

    def test_fasttext_alone_is_not_enough(self):
        # fastText names a language the others cannot detect: one vote, so und.
        self.assertEqual(combine(LONG, ("fa", 0.4), ("ckb", 0.9), ("ar", 0.9)),
                         (UND, 0.0, False, "no_majority"))

    def test_langdetect_missing(self):
        self.assertEqual(combine(LONG, ("pt", 0.5), ("es", 0.9), (None, 0.0)),
                         (UND, 0.0, False, "no_majority"))

    def test_no_answers(self):
        self.assertEqual(combine(LONG, (None, 0.0), (None, 0.0), (None, 0.0)),
                         (UND, 0.0, False, "no_majority"))

    def test_both_none_is_not_agreement(self):
        _, _, _, reason = combine(LONG, (None, 0.0), (None, 0.0), ("en", 0.9))
        self.assertEqual(reason, "no_majority")

    def test_lingua_and_langdetect_none_is_not_majority(self):
        _, _, _, reason = combine(LONG, (None, 0.0), ("en", 0.9), (None, 0.0))
        self.assertEqual(reason, "no_majority")

    def test_every_label_has_two_votes(self):
        for answers in ((("en", .9), ("en", .9), ("fr", .9)), (("de", .9), ("en", .9), ("en", .9)),
                        (("de", .9), ("en", .9), ("de", .9)), (("de", .9), ("en", .9), ("fr", .9))):
            lang, _, reliable, _ = combine(LONG, *answers)
            votes = sum(a[0] == lang for a in answers)
            self.assertEqual(reliable, lang != UND)
            self.assertTrue(lang == UND or votes >= 2)


class TestNormalize(unittest.TestCase):
    def test_case_and_aliases(self):
        self.assertEqual([normalize(c) for c in ("EN", "nb", "zh-cn", "iw", None)], ["en", "no", "zh", "he", None])

    def test_bcs_macrolanguage(self):
        self.assertEqual({normalize(c) for c in ("hr", "sr", "bs", "sh")}, {"hbs"})


if __name__ == "__main__":
    unittest.main()
