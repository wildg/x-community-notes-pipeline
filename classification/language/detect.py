"""Wrappers for the three language detectors.

Each detector returns (code, confidence) per text, with codes normalized to
ISO 639-1 where one exists, otherwise ISO 639-3. (None, 0.0) means the
detector gave no answer.

- lingua-py: main detector, high-accuracy mode, all 75 languages.
- fastText lid.176 via `fasttext-predict`: cross-check, 176 languages. The
  `fasttext` and `fasttext-numpy2` packages have no wheel for Python 3.13 on
  Apple silicon; `fasttext-predict` loads the same model file.
- langdetect: the professor's baseline, seeded so results repeat.
"""

import hashlib
import urllib.request
from importlib.metadata import version
from pathlib import Path

import fasttext
from langdetect import DetectorFactory, LangDetectException, detect_langs
from lingua import Language, LanguageDetectorBuilder

MODEL_URL = "https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin"
MODEL_PATH = Path(__file__).resolve().parent / "models" / "lid.176.bin"

# Codes that differ across detectors for the same language. Croatian, Serbian
# and Bosnian collapse to the macrolanguage hbs (ISO 639-3): the detectors
# split the same Latin-script text three ways, like pt-BR/pt-PT, which we
# also do not split.
ALIASES = {"nb": "no", "zh-cn": "zh", "zh-tw": "zh", "iw": "he", "in": "id", "ji": "yi", "jw": "jv",
           "hr": "hbs", "sr": "hbs", "bs": "hbs", "sh": "hbs"}


def normalize(code: str | None) -> str | None:
    if not code:
        return None
    code = code.lower()
    return ALIASES.get(code, code)


LINGUA_LANGS = frozenset(normalize(lang.iso_code_639_1.name) for lang in Language.all())


def ensure_model(path: Path = MODEL_PATH) -> str:
    """Download lid.176.bin on first use. Returns its sha256."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {MODEL_URL}")
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.rename(path)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def versions(model_sha256: str) -> dict:
    return {
        "lingua-language-detector": version("lingua-language-detector"),
        "fasttext-predict": version("fasttext-predict"),
        "lid.176.bin_sha256": model_sha256,
        "langdetect": version("langdetect"),
        # Part of the cache key: cached codes are stale when the aliases change.
        "code_aliases": ALIASES,
    }


def run_lingua(texts: list[str]) -> list[tuple[str | None, float]]:
    detector = LanguageDetectorBuilder.from_all_languages().with_preloaded_language_models().build()
    out = []
    for values in detector.compute_language_confidence_values_in_parallel(texts):
        top = values[0] if values else None
        if top is None or top.value <= 0:
            out.append((None, 0.0))
        else:
            out.append((normalize(top.language.iso_code_639_1.name), float(top.value)))
    return out


def run_fasttext(texts: list[str], model_path: Path = MODEL_PATH) -> list[tuple[str | None, float]]:
    model = fasttext.load_model(str(model_path))
    out = []
    for text in texts:
        # Batch predict in fasttext-predict returns labels without scores, so go one by one.
        labels, probs = model.predict(text.replace("\n", " "), k=1)
        if not labels:
            out.append((None, 0.0))
        else:
            out.append((normalize(labels[0].removeprefix("__label__")), min(float(probs[0]), 1.0)))
    return out


def run_langdetect(texts: list[str]) -> list[tuple[str | None, float]]:
    DetectorFactory.seed = 0
    out = []
    for text in texts:
        try:
            top = detect_langs(text)[0]
            out.append((normalize(top.lang), float(top.prob)))
        except LangDetectException:
            out.append((None, 0.0))
    return out
