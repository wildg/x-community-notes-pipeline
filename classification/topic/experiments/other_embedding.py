"""Experiment (not part of the pipeline): another embedding model under the same grouped cross-validation.

Run tfidf_ensemble.py first (it saves the TF-IDF probabilities this script reuses):
    .venv/bin/python classification/topic/experiments/other_embedding.py /tmp/topic_exp intfloat/multilingual-e5-large

Result on 2026-11-14 (macro-F1): e5-large 0.706, with TF-IDF 0.726, at about 94 texts a second.
"""
import sys, time
sys.path.insert(0, "classification/topic")
import duckdb, numpy as np, torch
import data, model, train
from label_claude import read_sheet
from sentence_transformers import SentenceTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, accuracy_score

con = duckdb.connect(); data.create_week(con)
ev = [r["summary_md5"] for r in read_sheet(data.WEEK_DIR / "topic_labels" / "eval_sheet.csv")]
bp, bt = data.held_out(con, ev)
rows = train.load_track_b(con, data.WEEK_DIR, bp, bt)
y = np.array([r["topic"] for r in rows]); g = np.array([r["tweet_id"] for r in rows])
classes = sorted(set(y))
name = sys.argv[2]
m = SentenceTransformer(name, device="mps"); m.max_seq_length = 256
prefix = "query: " if "e5" in name else ""
texts = [prefix + data.model_text(r["text"]) for r in rows]
order = sorted(range(len(texts)), key=lambda i: -len(texts[i]))
t = time.time()
v = m.encode([texts[i] for i in order], batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
x = np.empty_like(v); x[order] = v
print(f"embedded {len(texts)} in {time.time()-t:.0f}s ({len(texts)/(time.time()-t):.0f}/s) dim {x.shape[1]}", flush=True)
np.save(f"{sys.argv[1]}/x_{name.split('/')[-1]}.npy", x)
p_tf = np.load(sys.argv[1] + "/p_tf.npy")
for c in (4.0, 16.0, 64.0):
    p = np.zeros((len(y), len(classes)))
    for tr, te in model._folds(y, g):
        p[te] = LogisticRegression(C=c, class_weight="balanced", max_iter=3000).fit(x[tr], y[tr]).predict_proba(x[te])
    pred = np.array(classes)[p.argmax(1)]
    ens = np.array(classes)[(0.7 * np.log(p + 1e-9) + 0.3 * np.log(p_tf + 1e-9)).argmax(1)]
    print(f"{name} LR C={c}: macro-F1 {f1_score(y, pred, average='macro'):.4f} acc {accuracy_score(y, pred):.4f} | +tfidf {f1_score(y, ens, average='macro'):.4f} acc {accuracy_score(y, ens):.4f}", flush=True)
