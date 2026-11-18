"""Quality checks for the persisted wallet feature table."""

from __future__ import annotations

import math

import pandas as pd

from src.config import PROCESSED_DATA_DIR
from src.signals.distance import DEFAULT_MAX_HOPS
from src.signals.features import FEATURE_PATH


EXPECTED_COLUMNS = {
    "in_degree", "out_degree", "unique_counterparties", "avg_hold_seconds",
    "matched_outflow_count", "unusually_fast", "distance_to_known_bad", "distance_risk",
}
NONNEGATIVE_COLUMNS = {
    "in_degree", "out_degree", "unique_counterparties", "avg_hold_seconds",
    "matched_outflow_count", "distance_to_known_bad",
}
INTEGER_COLUMNS = {
    "in_degree", "out_degree", "unique_counterparties", "matched_outflow_count",
    "distance_to_known_bad",
}


def check_features(features: pd.DataFrame) -> dict[str, object]:
    """Return violation and outlier counts; only violations fail the CLI."""
    violations: dict[str, int] = {}
    if not isinstance(features.index, pd.MultiIndex) or list(features.index.names) != ["wallet", "chain"]:
        violations["invalid_index"] = 1
    else:
        violations["duplicate_keys"] = int(features.index.duplicated().sum())
        violations["null_keys"] = int(features.index.to_frame(index=False).isna().any(axis=1).sum())
        keys = features.index.to_frame(index=False)
        violations["invalid_keys"] = int(
            (~keys["wallet"].map(lambda value: isinstance(value, str) and bool(value))).sum()
            + (~keys["chain"].isin(["tron", "ethereum"])).sum()
        )
    violations["missing_columns"] = len(EXPECTED_COLUMNS - set(features.columns))
    violations["null_values"] = int(features.isna().sum().sum())
    numeric = features.select_dtypes(include="number")
    violations["non_finite_values"] = int((~numeric.map(math.isfinite)).sum().sum())
    violations["negative_values"] = sum(
        int((features[column] < 0).sum()) for column in NONNEGATIVE_COLUMNS if column in features
    )
    violations["non_integer_counts"] = sum(
        int(
            ((features[column] % 1 != 0)
             & features[column].map(lambda value: pd.notna(value) and math.isfinite(value))).sum()
        )
        for column in INTEGER_COLUMNS if column in features
    )
    violations["distance_out_of_range"] = (
        int((features["distance_to_known_bad"] > DEFAULT_MAX_HOPS + 1).sum())
        if "distance_to_known_bad" in features else 0
    )
    violations["distance_risk_out_of_range"] = (
        int((~features["distance_risk"].between(0, 1)).sum()) if "distance_risk" in features else 0
    )
    violations["non_boolean_fast_flag"] = (
        int((~features["unusually_fast"].isin([True, False])).sum()) if "unusually_fast" in features else 0
    )
    outliers = {}
    for column in numeric.columns:
        values = features[column].dropna()
        if len(values) < 4:
            outliers[column] = 0
            continue
        lower, upper = values.quantile([0.25, 0.75])
        spread = upper - lower
        outliers[column] = int(((values < lower - 1.5 * spread) | (values > upper + 1.5 * spread)).sum())
    return {"violations": violations, "outlier_counts": outliers, "passed": not any(violations.values())}


def main() -> None:
    path = FEATURE_PATH if FEATURE_PATH.exists() else PROCESSED_DATA_DIR / "wallet_features.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Feature parquet not found: {path}")
    report = check_features(pd.read_parquet(path))
    print(f"Quality report: {report}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
