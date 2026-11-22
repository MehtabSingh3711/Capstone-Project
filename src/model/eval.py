"""Metrics and validation-only operating-threshold selection."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def classification_metrics(y_true: np.ndarray, probabilities: np.ndarray, threshold: float) -> dict[str, float | int | None]:
    y = np.asarray(y_true, dtype=np.int64)
    p = np.asarray(probabilities, dtype=np.float64)
    if y.ndim != 1 or p.ndim != 1 or y.size != p.size:
        raise ValueError("labels and probabilities must be equal-length vectors")
    if y.size == 0:
        return {"count": 0, "positive_count": 0, "precision": 0.0, "recall": 0.0,
                "f1": 0.0, "roc_auc": None, "average_precision": None}
    if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError("probabilities must be finite and within [0, 1]")
    prediction = p >= threshold
    actual = y == 1
    tp = int(np.count_nonzero(prediction & actual))
    fp = int(np.count_nonzero(prediction & ~actual))
    fn = int(np.count_nonzero(~prediction & actual))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    has_both_classes = np.unique(y).size == 2
    return {
        "count": int(y.size),
        "positive_count": int(actual.sum()),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "roc_auc": float(roc_auc_score(y, p)) if has_both_classes else None,
        "average_precision": float(average_precision_score(y, p)) if actual.any() else None,
    }


def select_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> tuple[float, float]:
    """Choose the F1-maximizing threshold on validation predictions only."""
    y = np.asarray(y_true, dtype=np.int64)
    p = np.asarray(probabilities, dtype=np.float64)
    if y.ndim != 1 or p.ndim != 1 or y.size != p.size or y.size == 0:
        raise ValueError("threshold selection needs non-empty aligned vectors")
    if not np.isin(y, [0, 1]).all() or not np.isfinite(p).all():
        raise ValueError("threshold selection requires binary labels and finite probabilities")
    if not np.any(y == 1):
        return 1.0, 0.0
    # All distinct scores are candidates; use midpoint boundaries for exact ties.
    scores = np.unique(np.clip(p, 0.0, 1.0))
    candidates = np.unique(np.concatenate(([0.0, 1.0], scores)))
    best_threshold, best_f1 = 1.0, -1.0
    positives = int(np.count_nonzero(y == 1))
    for threshold in candidates:
        predicted = p >= threshold
        tp = int(np.count_nonzero(predicted & (y == 1)))
        fp = int(np.count_nonzero(predicted & (y == 0)))
        fn = positives - tp
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        if f1 > best_f1 or (f1 == best_f1 and threshold > best_threshold):
            best_f1, best_threshold = f1, float(threshold)
    return best_threshold, best_f1
