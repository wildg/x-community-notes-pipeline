"""Experiment (not part of the pipeline): fine-tune the encoder on the Track B labels.

One grouped 80/20 split of the training labels, never the test set. Arguments: scratch folder, model, epochs, learning rate.
    .venv/bin/python classification/topic/experiments/finetune.py /tmp/topic_exp intfloat/multilingual-e5-base 5 3e-5

Result on 2026-11-14 (macro-F1 on the held-out fifth): frozen embeddings 0.700, fine-tuned 0.718 after 4 epochs.
"""
import sys, time, math
sys.path.insert(0, "classification/topic")
import duckdb, numpy as np, torch
import data, model, train
from label_claude import read_sheet
from transformers import AutoTokenizer, AutoModel
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, accuracy_score

torch.manual_seed(0); np.random.seed(0)
name, epochs, lr = sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
con = duckdb.connect(); data.create_week(con)
ev = [r["summary_md5"] for r in read_sheet(data.WEEK_DIR / "topic_labels" / "eval_sheet.csv")]
bp, bt = data.held_out(con, ev)
rows = train.load_track_b(con, data.WEEK_DIR, bp, bt)
y_str = np.array([r["topic"] for r in rows]); g = np.array([r["tweet_id"] for r in rows])
classes = sorted(set(y_str)); y = np.array([classes.index(c) for c in y_str])
tr, te = next(iter(model._folds(y_str, g)))
prefix = "query: " if "e5" in name else ""
texts = [prefix + data.model_text(r["text"]) for r in rows]

# reference: frozen e5-base LR on the same split
x = train.vectors(rows, data.WEEK_DIR)
pred = LogisticRegression(C=4.0, class_weight="balanced", max_iter=3000).fit(x[tr], y[tr]).predict(x[te])
print(f"frozen e5-base LR on this split: macro-F1 {f1_score(y[te], pred, average='macro'):.4f} acc {accuracy_score(y[te], pred):.4f}", flush=True)

dev = "mps"
tok = AutoTokenizer.from_pretrained(name); enc = AutoModel.from_pretrained(name).to(dev)
head = torch.nn.Linear(enc.config.hidden_size, len(classes)).to(dev)
counts = np.bincount(y[tr], minlength=len(classes)); w = torch.tensor((counts.sum() / (len(classes) * counts)) ** 0.5, dtype=torch.float32, device=dev)
loss_fn = torch.nn.CrossEntropyLoss(weight=w)
params = [{"params": enc.parameters(), "lr": lr}, {"params": head.parameters(), "lr": lr * 20}]
opt = torch.optim.AdamW(params, weight_decay=0.01)
B = 16; steps = epochs * math.ceil(len(tr) / B); warm = int(0.1 * steps)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: (s + 1) / warm if s < warm else max(0.0, (steps - s) / (steps - warm)))

def logits(batch_texts):
    b = tok(batch_texts, padding=True, truncation=True, max_length=192, return_tensors="pt").to(dev)
    h = enc(**b).last_hidden_state; m = b["attention_mask"].unsqueeze(-1).float()
    return head((h * m).sum(1) / m.sum(1))

def evaluate():
    enc.eval(); out = []
    order = sorted(te, key=lambda i: -len(texts[i]))
    with torch.no_grad():
        for i in range(0, len(order), 64):
            out += logits([texts[j] for j in order[i:i + 64]]).argmax(1).cpu().tolist()
    enc.train()
    p = np.empty(len(order), dtype=int); p[:] = out
    yt = y[order]
    return f1_score(yt, p, average="macro"), accuracy_score(yt, p)

t = time.time(); step = 0
for ep in range(epochs):
    perm = np.random.permutation(tr)
    for i in range(0, len(perm), B):
        idx = perm[i:i + B]
        loss = loss_fn(logits([texts[j] for j in idx]), torch.tensor(y[idx], device=dev))
        loss.backward(); torch.nn.utils.clip_grad_norm_(enc.parameters(), 1.0)
        opt.step(); sched.step(); opt.zero_grad(); step += 1
    f1, acc = evaluate()
    print(f"epoch {ep + 1}: macro-F1 {f1:.4f} acc {acc:.4f} ({time.time() - t:.0f}s)", flush=True)
