"""Scoring math for the topic classifier. Pure functions over label lists and numpy arrays."""

from collections import Counter

import numpy as np
from scipy.optimize import nnls


def cohen_kappa(a: list, b: list) -> float:
    """Agreement between two labelers beyond chance. 1.0 when they always agree."""
    n = len(a)
    if n == 0 or n != len(b):
        raise ValueError("need two label lists of the same non-zero length")
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def confusion(y_true: list, y_pred: list, labels: list, weights: list | None = None) -> np.ndarray:
    """Matrix[i, j] = weight of notes with true label i and predicted label j."""
    index = {label: i for i, label in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)))
    for k, (t, p) in enumerate(zip(y_true, y_pred)):
        m[index[t], index[p]] += 1.0 if weights is None else weights[k]
    return m


def per_class(matrix: np.ndarray, labels: list) -> dict:
    """Precision, recall, F1 and support per label, from a confusion matrix."""
    out = {}
    for i, label in enumerate(labels):
        tp, support, predicted = matrix[i, i], matrix[i].sum(), matrix[:, i].sum()
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        out[label] = {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
                      "support": round(float(support), 2)}
    return out


def macro_f1(matrix: np.ndarray) -> float:
    """Mean F1 over the labels that have at least one true note. Labels absent from the truth are skipped."""
    scores = []
    for i in range(len(matrix)):
        support, predicted = matrix[i].sum(), matrix[:, i].sum()
        if support:
            tp = matrix[i, i]
            scores.append(2 * tp / (support + predicted))
    return float(np.mean(scores)) if scores else 0.0


def accuracy(matrix: np.ndarray) -> float:
    total = matrix.sum()
    return float(np.trace(matrix) / total) if total else 0.0


def score(y_true: list, y_pred: list, labels: list) -> dict:
    m = confusion(y_true, y_pred, labels)
    return {"n": len(y_true), "accuracy": round(accuracy(m), 4), "macro_f1": round(macro_f1(m), 4)}


def bootstrap(y_true: list, y_pred: list, labels: list, groups: list | None = None,
              reps: int = 1000, seed: int = 0) -> dict:
    """95% intervals for macro-F1. With `groups` (two values), also for the gap between the groups."""
    rng = np.random.default_rng(seed)
    index = {label: i for i, label in enumerate(labels)}
    t = np.array([index[x] for x in y_true])
    p = np.array([index[x] for x in y_pred])
    k = len(labels)

    def f1_of(rows: np.ndarray) -> float:
        m = np.zeros((k, k))
        np.add.at(m, (t[rows], p[rows]), 1)
        return macro_f1(m)

    n = len(t)
    all_rows = np.arange(n)
    overall, gaps = [], []
    names = sorted(set(groups)) if groups is not None else []
    g = np.array(groups) if groups is not None else None
    for _ in range(reps):
        rows = rng.integers(0, n, n)
        overall.append(f1_of(rows))
        if len(names) == 2:
            gaps.append(f1_of(rows[g[rows] == names[0]]) - f1_of(rows[g[rows] == names[1]]))
    out = {"macro_f1": round(f1_of(all_rows), 4),
           "macro_f1_ci95": [round(float(x), 4) for x in np.percentile(overall, [2.5, 97.5])]}
    if len(names) == 2:
        point = f1_of(all_rows[g == names[0]]) - f1_of(all_rows[g == names[1]])
        out["gap"] = {"groups": f"{names[0]} minus {names[1]}", "macro_f1_gap": round(point, 4),
                      "ci95": [round(float(x), 4) for x in np.percentile(gaps, [2.5, 97.5])]}
    return out


def corrected_shares(predicted_counts: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """True topic shares implied by predicted counts and a test confusion matrix.

    The model's predicted share is q = p @ M, where p is the true share and
    M[i, j] = P(predicted j | true i). Solve for p with p >= 0, then scale to
    sum to 1. A true label with no test notes keeps its own column (identity row).
    """
    m = matrix.astype(float).copy()
    for i in range(len(m)):
        row = m[i].sum()
        if row:
            m[i] /= row
        else:
            m[i] = 0
            m[i, i] = 1.0
    q = predicted_counts / predicted_counts.sum()
    p, _ = nnls(m.T, q)
    return p / p.sum() if p.sum() else q
