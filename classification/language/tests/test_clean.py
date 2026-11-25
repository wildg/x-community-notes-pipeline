import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clean import clean, unescape  # noqa: E402


class TestUnescape(unittest.TestCase):
    def test_single_entity(self):
        self.assertEqual(unescape("&quot;hi&quot;"), '"hi"')

    def test_double_escaped(self):
        self.assertEqual(unescape("&amp;quot;hi&amp;quot;"), '"hi"')

    def test_apostrophe(self):
        self.assertEqual(unescape("it&#39;s"), "it's")

    def test_ampersand(self):
        self.assertEqual(unescape("AT&amp;T"), "AT&T")

    def test_plain_text_unchanged(self):
        self.assertEqual(unescape("no entities here"), "no entities here")


class TestClean(unittest.TestCase):
    def check(self, raw, expected, n_urls=None):
        text, n = clean(raw)
        self.assertEqual(text, expected)
        if n_urls is not None:
            self.assertEqual(n, n_urls)

    def test_none(self):
        self.check(None, "", 0)

    def test_empty(self):
        self.check("", "", 0)

    def test_https_url(self):
        self.check("See https://fullfact.org/culture/x-y-z/ for details", "See for details", 1)

    def test_http_url(self):
        self.check("Source: http://example.com/a?b=c", "Source:", 1)

    def test_www_url(self):
        self.check("Read www.bbc.co.uk/news/123 now", "Read now", 1)

    def test_bare_domain_with_path(self):
        self.check("This violates x.com/tos", "This violates", 1)

    def test_bare_domain_known_tld(self):
        self.check("According to reuters.com the claim is false", "According to the claim is false", 1)

    def test_bare_domain_cctld(self):
        self.check("Fuente: elpais.es y otros", "Fuente: y otros", 1)

    def test_subdomain(self):
        self.check("See en.wikipedia.org/wiki/Foo", "See", 1)

    def test_multiple_urls(self):
        self.check("a https://a.com b https://b.org/x c", "a b c", 2)

    def test_url_at_end_with_newline(self):
        self.check("Text here.\n\nhttps://t.co/abc", "Text here.", 1)

    def test_us_abbreviation_kept(self):
        self.check("The U.S. economy grew", "The U.S. economy grew", 0)

    def test_eg_kept(self):
        self.check("Some cases, e.g. this one", "Some cases, e.g. this one", 0)

    def test_missing_space_after_period_kept(self):
        self.check("It ended.The next day", "It ended.The next day", 0)

    def test_decimal_kept(self):
        self.check("Inflation was 3.5 percent", "Inflation was 3.5 percent", 0)

    def test_version_number_kept(self):
        self.check("iOS 17.2.1 fixed it", "iOS 17.2.1 fixed it", 0)

    def test_mention_removed(self):
        self.check("@elonmusk said this", "said this", 0)

    def test_mention_mid_text(self):
        self.check("Posted by @user_1 yesterday", "Posted by yesterday", 0)

    def test_email_at_sign_not_a_mention(self):
        text, _ = clean("write to info@example.com")
        self.assertTrue(text.startswith("write to info@"))

    def test_entities_then_url(self):
        self.check("&quot;Fake&quot; https://x.com/a/status/1", '"Fake"', 1)

    def test_whitespace_collapsed(self):
        self.check("a\n\n  b\t\tc", "a b c", 0)

    def test_link_only_note_becomes_empty(self):
        self.check("https://x.com/a/status/1 https://bbc.com/x", "", 2)

    def test_unicode_kept(self):
        self.check("Der Fischbrunnen verfügt über keine Umwälzpumpe:", "Der Fischbrunnen verfügt über keine Umwälzpumpe:", 0)

    def test_cjk_kept(self):
        self.check("これは誤りです https://www.nhk.or.jp/a", "これは誤りです", 1)

    def test_arabic_kept(self):
        self.check("هذا الادعاء غير صحيح", "هذا الادعاء غير صحيح", 0)

    def test_url_with_unicode_path(self):
        self.check("Ver https://es.wikipedia.org/wiki/Bogotá aquí", "Ver aquí", 1)

    def test_parenthesized_url(self):
        text, n = clean("(https://example.com/a)")
        self.assertEqual(n, 1)
        self.assertEqual(text, "(")


if __name__ == "__main__":
    unittest.main()
