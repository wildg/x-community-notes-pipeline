"""Baselines every trained track has to beat. None of them uses a training label.

- e5 zero-shot: each note goes to the topic whose definition is nearest in
  embedding space. Same embedding model as the classifier.
- NLI zero-shot: mDeBERTa-v3 trained on XNLI scores "This text is about X."
  for each topic. Slow, so answers are cached and it runs on the dev and test
  notes only.
"""

import hashlib
import json
from pathlib import Path

import numpy as np

import embed
import taxonomy

NLI_MODEL = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
NLI_REVISION = "b5113eb38ab63efdd7f280f8c144ea8b13f978ce"  # Hugging Face commit, 2024-04-11
NLI_TEMPLATE = "This text is about {}."
NLI_MAX_CHARS = 1000

_T = json.loads(taxonomy.PATH.read_text(encoding="utf-8"))
_NLI_NAMES = {t["code"]: t["name"].lower() for t in _T["topics"]}
_NLI_NAMES.update({taxonomy.OTHER: "some other subject", taxonomy.UNCLEAR: "nothing in particular"})


def e5_zero_shot(x: np.ndarray, base: Path) -> list[str]:
    """Nearest topic definition by cosine similarity (vectors are unit length)."""
    texts = {hashlib.md5(s.encode("utf-8")).hexdigest(): s
             for s in (f"{t['name']}: {t['definition']}" for t in _T["topics"])}
    vecs = embed.embed(texts, base)
    topic_matrix = np.vstack([vecs[md5] for md5 in texts])  # dict order = taxonomy order
    return [taxonomy.TOPICS[i] for i in (x @ topic_matrix.T).argmax(axis=1)]


def nli_zero_shot(texts_by_md5: dict[str, str], cache_path: Path) -> dict[str, str]:
    """Topic per text from the NLI model. Reads and extends a JSON cache."""
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    todo = [md5 for md5 in texts_by_md5 if md5 not in cache]
    if todo:
        import torch
        from transformers import pipeline

        device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        nli = pipeline("zero-shot-classification", model=NLI_MODEL, revision=NLI_REVISION, device=device)
        codes = list(_NLI_NAMES)
        names = [_NLI_NAMES[c] for c in codes]
        for i in range(0, len(todo), 8):
            batch = todo[i:i + 8]
            answers = nli([texts_by_md5[m][:NLI_MAX_CHARS] or "." for m in batch], names,
                          hypothesis_template=NLI_TEMPLATE, batch_size=8)
            for md5, answer in zip(batch, answers):
                cache[md5] = codes[names.index(answer["labels"][0])]
            print(f"  nli {min(i + 8, len(todo))}/{len(todo)}", flush=True)
        cache_path.write_text(json.dumps(cache))
    return {md5: cache[md5] for md5 in texts_by_md5}
