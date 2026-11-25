"""Text cleaning before language detection (master doc section 3.2).

99.9% of notes carry a URL, and URL slugs are mostly English words, so they
pull every detector toward English. About 15% carry HTML entities, often
double-escaped (`&amp;quot;`). Both go before detection, and the length check
runs on the cleaned text.
"""

import html
import re

# Bare domains need a known TLD unless a path follows, so "end.The" or "U.S."
# are left alone while "reuters.com" and "x.com/tos" are removed.
_TLDS = (
    "com|org|net|gov|edu|int|mil|info|news|io|co|ai|ly|me|tv|app|dev|eu|"
    "uk|us|ca|au|nz|ie|de|fr|es|it|pt|nl|be|ch|at|pl|se|no|dk|fi|gr|ru|ua|tr|"
    "jp|kr|cn|tw|hk|in|id|ph|my|sg|th|vn|pk|il|ir|ae|sa|eg|za|ng|ke|"
    "br|mx|ar|cl|pe|ve|uy|py|bo|ec|cu"
)
_URL = re.compile(
    r"https?://\S+"
    r"|www\.\S+"
    r"|\b(?:[a-z0-9-]+\.)+[a-z]{2,}/\S*"
    rf"|\b(?:[a-z0-9-]+\.)+(?:{_TLDS})\b(?!\.\w)",
    re.IGNORECASE,
)
_MENTION = re.compile(r"(?<![\w@])@\w+")
_SPACE = re.compile(r"\s+")


def unescape(text: str) -> str:
    """Decode HTML entities until the text stops changing (handles `&amp;quot;`)."""
    for _ in range(3):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    return text


def clean(text: str | None) -> tuple[str, int]:
    """Return (clean_text, n_urls): entities decoded, URLs and @mentions removed, whitespace collapsed."""
    if not text:
        return "", 0
    text = unescape(text)
    text, n_urls = _URL.subn(" ", text)
    text = _MENTION.sub(" ", text)
    return _SPACE.sub(" ", text).strip(), n_urls
