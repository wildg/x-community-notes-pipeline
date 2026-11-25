"""Experiment (not part of the pipeline): character TF-IDF features next to the embeddings.

Scored by grouped cross-validation on the Track B training labels, never on the test set.
Run from the repo root. The argument is a scratch folder for the saved probabilities:
    .venv/bin/python classification/topic/experiments/tfidf_ensemble.py /tmp/topic_exp

Result on 2026-11-14 (macro-F1): embeddings 0.685, TF-IDF 0.573, both 0.708.
"""
import sys, time
sys.path.insert(0, "classification/topic")
import duckdb, numpy as np
import data, embed, model, train
from label_claude import read_sheet
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, accuracy_score
from scipy.sparse import hstack

con = duckdb.connect(); data.create_week(con)
ev = [r["summary_md5"] for r in read_sheet(data.WEEK_DIR / "topic_labels" / "eval_sheet.csv")]
bp, bt = data.held_out(con, ev)
rows = train.load_track_b(con, data.WEEK_DIR, bp, bt)
y = np.array([r["topic"] for r in rows]); g = np.array([r["tweet_id"] for r in rows])
classes = sorted(set(y)); idx = {c: i for i, c in enumerate(classes)}
print(len(rows), "rows")
folds = list(model._folds(y, g))

def oof(fit_predict):
    p = np.zeros((len(y), len(classes)))
    for tr, te in folds:
        p[te] = fit_predict(tr, te)
    return p
def report(name, p):
    pred = np.array(classes)[p.argmax(1)]
    print(f"{name:34s} macro-F1 {f1_score(y, pred, average='macro'):.4f}  acc {accuracy_score(y, pred):.4f}", flush=True)

x = train.vectors(rows, data.WEEK_DIR)
def emb_lr(c):
    def f(tr, te):
        return LogisticRegression(C=c, class_weight="balanced", max_iter=3000).fit(x[tr], y[tr]).predict_proba(x[te])
    return f
p_emb = oof(emb_lr(4.0)); report("e5-base LR C=4", p_emb)

texts = [r["text"].lower() for r in rows]
def tfidf(c):
    def f(tr, te):
        wv = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, max_features=300000)
        a = wv.fit_transform([texts[i] for i in tr]); b = wv.transform([texts[i] for i in te])
        return LogisticRegression(C=c, class_weight="balanced", max_iter=3000).fit(a, y[tr]).predict_proba(b)
    return f
for c in (10.0, 30.0):
    t = time.time(); p_tf = oof(tfidf(c)); report(f"tfidf char LR C={c} ({time.time()-t:.0f}s)", p_tf)
    for w in (0.3, 0.5):
        report(f"  ensemble w_tfidf={w}", (1 - w) * np.log(p_emb + 1e-9) + w * np.log(p_tf + 1e-9))
np.save(sys.argv[1] + "/p_emb.npy", p_emb); np.save(sys.argv[1] + "/p_tf.npy", p_tf)
