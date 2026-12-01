"""Evaluate saved wallet rankings without importing the training stack."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

SEED = 42
K_VALUES = (20, 100, 500, 2180)


def _validate(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"address", "split", "isp", "score"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"prediction file missing columns: {sorted(missing)}")
    pressure = frame.loc[frame["split"].eq("test_pressure")].copy()
    if pressure.empty:
        raise ValueError("no test_pressure prediction rows")
    pressure["address"] = pressure["address"].astype(str)
    pressure["isp"] = pd.to_numeric(pressure["isp"], errors="raise")
    pressure["score"] = pd.to_numeric(pressure["score"], errors="raise")
    if pressure["address"].duplicated().any():
        raise ValueError("duplicate test_pressure addresses")
    if not pressure["isp"].isin([0, 1]).all():
        raise ValueError("test_pressure isp labels must be binary 0/1")
    if not np.isfinite(pressure["score"].to_numpy(dtype=float)).all():
        raise ValueError("test_pressure scores must be finite")
    return pressure.sort_values(["score", "address"], ascending=[False, True], kind="mergesort").reset_index(drop=True)


def _ci(values: list[float], point: float) -> dict:
    finite = np.asarray([v for v in values if np.isfinite(v)], dtype=float)
    if not len(finite):
        return {"value": _clean(point), "ci95": [None, None]}
    lo, hi = np.quantile(finite, [0.025, 0.975])
    return {"value": _clean(point), "ci95": [_clean(lo), _clean(hi)]}


def _clean(value):
    return float(value) if np.isfinite(value) else None


def _ranking_stats(y: np.ndarray, k: int) -> dict:
    n = len(y)
    actual_k = min(k, n)
    tp = int(y[:actual_k].sum())
    positives = int(y.sum())
    return {
        "requested_k": k,
        "alerts": actual_k,
        "true_positives": tp,
        "precision": tp / actual_k if actual_k else 0.0,
        "recall": tp / positives if positives else 0.0,
        "per_10000_wallets": tp / n * 10000 if n else 0.0,
        "recall_per_10000": tp / positives * 10000 if positives else 0.0,
    }


def _exact_thresholds(frame: pd.DataFrame, requested: int) -> dict:
    n = len(frame)
    k = min(requested, n)
    if k == 0:
        return {"requested_alerts": requested, "alerts_possible": 0, "exact_top_k_attainable": False, "score_only_attainable": False, "threshold_score": None, "selected_addresses": []}
    cutoff = float(frame.iloc[k - 1]["score"])
    score_alerts = int(frame["score"].ge(cutoff).sum())
    return {
        "requested_alerts": requested,
        "alerts_possible": k,
        "exact_top_k_attainable": True,
        "score_only_attainable": score_alerts == k and requested <= n,
        "threshold_score": cutoff,
        "score_only_alerts_at_threshold": score_alerts,
        "tie_break": "address ascending",
        "selected_addresses": frame.iloc[:k]["address"].tolist(),
    }


def evaluate(frame: pd.DataFrame, bootstrap_resamples: int = 1000) -> dict:
    """Compute ranking metrics and deterministic percentile bootstrap intervals."""
    if bootstrap_resamples < 1:
        raise ValueError("bootstrap_resamples must be positive")
    ordered = _validate(frame)
    y = ordered["isp"].to_numpy(dtype=np.int8)
    scores = ordered["score"].to_numpy(dtype=float)
    n, positives = len(y), int(y.sum())
    rng = np.random.default_rng(SEED)
    boot = {"auc": [], "ap": [], **{f"p{k}": [] for k in K_VALUES}, **{f"r{k}": [] for k in K_VALUES}}
    for _ in range(bootstrap_resamples):
        idx = rng.integers(0, n, n)
        by, bs = y[idx], scores[idx]
        if len(np.unique(by)) == 2:
            boot["auc"].append(float(roc_auc_score(by, bs)))
            boot["ap"].append(float(average_precision_score(by, bs)))
        order = np.lexsort((ordered.iloc[idx]["address"].astype(str).to_numpy(), -bs))
        by_ranked = by[order]
        for k in K_VALUES:
            stat = _ranking_stats(by_ranked, k)
            boot[f"p{k}"].append(stat["precision"])
            boot[f"r{k}"].append(stat["recall"])

    metrics = {str(k): _ranking_stats(y, k) for k in K_VALUES}
    for k, stat in metrics.items():
        stat["precision_ci95"] = _ci(boot[f"p{k}"], stat["precision"])["ci95"]
        stat["recall_ci95"] = _ci(boot[f"r{k}"], stat["recall"])["ci95"]
    auc = roc_auc_score(y, scores) if len(np.unique(y)) == 2 else float("nan")
    ap = average_precision_score(y, scores) if positives else float("nan")
    # Lowest score threshold that reaches at least 80% recall; ties are included.
    if positives:
        thresholds = np.unique(scores)[::-1]
        candidates = [(float(t), int(((scores >= t) & (y == 1)).sum())) for t in thresholds]
        selected = next(((t, tp) for t, tp in candidates if tp / positives >= 0.8), None)
    else:
        selected = None
    if selected:
        threshold, tp80 = selected
        fp80 = int(((scores >= threshold) & (y == 0)).sum())
        negs = n - positives
        fpr = fp80 / negs if negs else float("nan")
        fpr_result = {"threshold": threshold, "recall": tp80 / positives, "false_positives": fp80, "fpr": _clean(fpr)}
    else:
        fpr_result = {"threshold": None, "recall": None, "false_positives": None, "fpr": None}
    return {
        "cohort": "test_pressure",
        "wallets": n,
        "positives": positives,
        "negatives": n - positives,
        "ranking_policy": "score descending, address ascending for ties",
        "precision_at_k": metrics,
        "roc_auc": _ci(boot["auc"], auc),
        "average_precision": _ci(boot["ap"], ap),
        "fpr_at_80_percent_recall": fpr_result,
        "exact_alert_thresholds": {str(k): _exact_thresholds(ordered, k) for k in (20, 100)},
        "bootstrap": {"resamples": bootstrap_resamples, "seed": SEED, "interval": "percentile 95%", "undefined_single_class_resamples_excluded": True},
    }


def _markdown(result: dict) -> str:
    rows = ["| k | Alerts | Precision | Recall | TP per 10,000 wallets |", "|---:|---:|---:|---:|---:|"]
    for k, s in result["precision_at_k"].items():
        rows.append(f"| {k} | {s['alerts']} | {s['precision']:.4f} | {s['recall']:.4f} | {s['per_10000_wallets']:.2f} |")
    return "# Test pressure ranking evaluation\n\n" + "\n".join(rows) + "\n"


def run(pred_dir: Path, out: Path, bootstrap_resamples: int = 1000) -> dict:
    pred_dir, out = Path(pred_dir), Path(out)
    path = pred_dir / "predictions_test_pressure.csv"
    result = evaluate(pd.read_csv(path), bootstrap_resamples=bootstrap_resamples)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    out.with_suffix(".md").write_text(_markdown(result), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pred-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    run(args.pred_dir, args.out)


if __name__ == "__main__":
    main()
