"""The topic classifier: logistic regression over sentence embeddings.

Both tracks train this same model. Only the training labels differ. Weights
are saved as plain numpy arrays plus a JSON card, so predicting needs no
scikit-learn and the files are safe to load.
"""

import json
from pathlib import Path

import numpy as np

import taxonomy

MODELS_DIR = Path(__file__).resolve().parent / "models"
C_GRID = (1.0, 4.0, 16.0, 64.0)
CV_FOLDS = 5
SECONDARY_MIN = 0.25   # a second topic is reported when its probability reaches this
HEAD_MIN_F1 = 0.70     # a flag or subtopic head ships only at this cross-validated F1
HEAD_MIN_POSITIVES = 30


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _fit(x: np.ndarray, y: np.ndarray, c: float):
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(C=c, class_weight="balanced", max_iter=3000).fit(x, y)


def _folds(y: np.ndarray, groups: np.ndarray):
    from sklearn.model_selection import StratifiedGroupKFold

    return StratifiedGroupKFold(n_splits=CV_FOLDS, shuffle=True, random_state=0).split(y, y, groups)


def cv_predict(x: np.ndarray, y: np.ndarray, groups: np.ndarray, c: float) -> np.ndarray:
    """Out-of-fold predictions. Folds keep notes on one post together."""
    pred = np.empty(len(y), dtype=y.dtype)
    for train, test in _folds(y, groups):
        pred[test] = _fit(x[train], y[train], c).predict(x[test])
    return pred


def _macro_f1(y: np.ndarray, pred: np.ndarray) -> float:
    from sklearn.metrics import f1_score

    return float(f1_score(y, pred, average="macro"))


def fit_head(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> dict:
    """Pick C by grouped cross-validation, then fit on everything. Returns weights and the CV score."""
    scores = {c: _macro_f1(y, cv_predict(x, y, groups, c)) for c in C_GRID}
    best = max(scores, key=scores.get)
    clf = _fit(x, y, best)
    coef, intercept = clf.coef_, clf.intercept_
    if len(clf.classes_) == 2 and coef.shape[0] == 1:  # binary: expand to one row per class
        coef, intercept = np.vstack([-coef[0], coef[0]]) / 2, np.array([-intercept[0], intercept[0]]) / 2
    return {"classes": [str(c) for c in clf.classes_], "coef": coef.astype(np.float32),
            "intercept": intercept.astype(np.float32), "C": best,
            "cv_macro_f1": round(scores[best], 4), "cv_macro_f1_by_C": {str(c): round(s, 4) for c, s in scores.items()}}


def binary_f1(y: np.ndarray, pred: np.ndarray) -> float:
    tp = int(((y == "1") & (pred == "1")).sum())
    return 2 * tp / max(1, int((y == "1").sum()) + int((pred == "1").sum()))


def save(name: str, heads: dict, card: dict, folder: Path = MODELS_DIR) -> None:
    """heads = {"topic": head, optional "subtopic": head, optional flag heads}."""
    folder.mkdir(exist_ok=True)
    arrays = {}
    card = {**card, "heads": {}}
    for key, head in heads.items():
        arrays[f"{key}__coef"], arrays[f"{key}__intercept"] = head["coef"], head["intercept"]
        card["heads"][key] = {k: v for k, v in head.items() if k not in ("coef", "intercept")}
    np.savez(folder / f"{name}.npz", **arrays)
    (folder / f"{name}.json").write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load(name: str, folder: Path = MODELS_DIR) -> dict:
    card = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    with np.load(folder / f"{name}.npz") as z:
        heads = {key: {**meta, "coef": z[f"{key}__coef"], "intercept": z[f"{key}__intercept"]}
                 for key, meta in card["heads"].items()}
    return {"name": name, "card": card, "heads": heads}


def proba(head: dict, x: np.ndarray, classes: tuple = None) -> np.ndarray:
    """Class probabilities. With `classes`, columns follow that order and unknown classes get 0."""
    p = _softmax(x @ head["coef"].T + head["intercept"])
    if classes is None:
        return p
    out = np.zeros((len(x), len(classes)), dtype=p.dtype)
    for j, c in enumerate(head["classes"]):
        out[:, classes.index(c)] = p[:, j]
    return out


def predict(model: dict, x: np.ndarray) -> list[dict]:
    """One dict per row: topic, confidence, secondary topic, subtopic and flags (None where no head shipped)."""
    heads = model["heads"]
    p = proba(heads["topic"], x, taxonomy.TOPICS)
    order = np.argsort(-p, axis=1)
    sub = proba(heads["subtopic"], x) if "subtopic" in heads else None
    flags = {f: proba(heads[f], x) for f in taxonomy.FLAGS if f in heads}
    out = []
    for i in range(len(x)):
        first, second = order[i, 0], order[i, 1]
        topic = taxonomy.TOPICS[first]
        secondary = taxonomy.TOPICS[second] if p[i, second] >= SECONDARY_MIN else None
        subtopic = None
        if sub is not None and taxonomy.WAR in (topic, secondary):
            subtopic = heads["subtopic"]["classes"][int(sub[i].argmax())]
        out.append({
            "topic": topic, "topic_confidence": float(p[i, first]),
            "secondary_topic": secondary, "secondary_confidence": float(p[i, second]) if secondary else None,
            "subtopic": subtopic,
            **{f: (bool(flags[f][i, heads[f]["classes"].index("1")] >= 0.5) if f in flags else None)
               for f in taxonomy.FLAGS},
        })
    return out
