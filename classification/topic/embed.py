"""Sentence embeddings for note texts, cached by summary_md5.

Model: intfloat/multilingual-e5-base at a pinned revision. It covers about
100 languages and runs on a laptop (Apple MPS, CUDA or CPU). Texts get the
"query: " prefix the model card asks for on classification inputs.

The cache is a folder of .npz parts (md5s + float32 vectors), one folder per
model revision. A rerun embeds only texts it has not seen.

Usage (embeds the week, and pool.parquet if sample.py wrote one):
    .venv/bin/python classification/topic/embed.py
"""

import argparse
import time
from pathlib import Path

import duckdb
import numpy as np

import data

MODEL_NAME = "intfloat/multilingual-e5-base"
MODEL_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"  # Hugging Face commit, 2026-04-02
PREFIX = "query: "
MAX_TOKENS = 256
BATCH = 64
PART_SIZE = 20_000  # texts per cache file, so a stopped run loses little


def model_tag() -> str:
    return f"{MODEL_NAME.split('/')[-1]}@{MODEL_REVISION[:8]}"


def cache_dir(base: Path) -> Path:
    return base / data.CACHE_DIRNAME / model_tag()


def load_cache(base: Path) -> dict[str, np.ndarray]:
    """Every cached vector under `base`, by summary_md5."""
    out = {}
    for part in sorted(cache_dir(base).glob("part-*.npz")):
        with np.load(part) as z:
            out.update(zip(z["md5"].tolist(), z["vec"]))
    return out


def embed(texts_by_md5: dict[str, str], base: Path) -> dict[str, np.ndarray]:
    """Vectors for the given {summary_md5: model text}. Reads the cache, embeds the rest, extends the cache."""
    cache = load_cache(base)
    todo = sorted(md5 for md5 in texts_by_md5 if md5 not in cache)
    print(f"embed: {len(texts_by_md5)} texts, {len(texts_by_md5) - len(todo)} cached, {len(todo)} to embed", flush=True)
    if todo:
        import torch
        from sentence_transformers import SentenceTransformer

        device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION, device=device)
        model.max_seq_length = MAX_TOKENS
        folder = cache_dir(base)
        folder.mkdir(parents=True, exist_ok=True)
        next_part = len(list(folder.glob("part-*.npz")))
        start = time.time()
        for i in range(0, len(todo), PART_SIZE):
            md5s = todo[i:i + PART_SIZE]
            # Longest first keeps padding low inside a batch.
            order = sorted(range(len(md5s)), key=lambda j: -len(texts_by_md5[md5s[j]]))
            vecs = model.encode([PREFIX + texts_by_md5[md5s[j]] for j in order], batch_size=BATCH,
                                normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
            vecs = vecs.astype(np.float32)[np.argsort(order)]
            tmp = folder / f"part-{next_part:05d}.tmp.npz"
            np.savez(tmp, md5=np.array(md5s), vec=vecs)
            tmp.replace(folder / f"part-{next_part:05d}.npz")
            next_part += 1
            cache.update(zip(md5s, vecs))
            done = i + len(md5s)
            print(f"  {done}/{len(todo)} ({done / (time.time() - start):.0f} texts/s, {device})", flush=True)
    return {md5: cache[md5] for md5 in texts_by_md5}


def texts_from(con, parquet: Path) -> dict[str, str]:
    rows = con.execute(f"SELECT summary_md5, any_value(summary) FROM read_parquet('{parquet}') GROUP BY 1").fetchall()
    return {md5: data.model_text(summary) for md5, summary in rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=Path, default=data.WEEK_DIR)
    args = ap.parse_args()
    con = duckdb.connect()
    texts = texts_from(con, args.week / "note_text.parquet")
    pool = args.week / data.LABELS_DIRNAME / "pool.parquet"
    if pool.exists():
        texts.update(texts_from(con, pool))
    embed(texts, args.week)


if __name__ == "__main__":
    main()
