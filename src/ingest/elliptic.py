"""Load and summarize the official Elliptic++ transaction dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src.config import METRICS_DIR, RAW_DATA_DIR

DEFAULT_DATA_DIR = RAW_DATA_DIR / "elliptic"
LABELS = {1: "illicit", 2: "licit", 3: "unknown"}
SOURCE_URL = "https://github.com/git-disl/EllipticPlusPlus"


def load_elliptic(
    features_path: str | Path = DEFAULT_DATA_DIR / "txs_features.csv",
    classes_path: str | Path = DEFAULT_DATA_DIR / "txs_classes.csv",
) -> pd.DataFrame:
    """Load feature rows and attach normalized labels using transaction IDs."""
    features = pd.read_csv(features_path)
    classes = pd.read_csv(classes_path)
    required_features = {"txId", "Time step"}
    if not required_features.issubset(features.columns):
        raise ValueError(f"Feature CSV must contain {sorted(required_features)}")
    if not {"txId", "class"}.issubset(classes.columns):
        raise ValueError("Class CSV must contain 'txId' and 'class'")
    if features["txId"].duplicated().any() or classes["txId"].duplicated().any():
        raise ValueError("Transaction IDs must be unique in both CSV files")
    if features["txId"].isna().any() or classes["txId"].isna().any():
        raise ValueError("Transaction IDs cannot be missing")
    feature_ids = set(features["txId"])
    class_ids_set = set(classes["txId"])
    if feature_ids != class_ids_set:
        raise ValueError("Feature and class CSVs must contain matching transaction IDs")

    classes = classes.copy()
    class_ids = pd.to_numeric(classes["class"], errors="coerce")
    if class_ids.isna().any() or not class_ids.isin(LABELS).all():
        raise ValueError("Classes must use Elliptic++ IDs 1, 2, or 3")
    classes["class_id"] = class_ids.astype("int8")
    classes["label"] = classes["class_id"].map(LABELS)
    classes = classes.drop(columns="class")
    merged = features.merge(classes, on="txId", how="left", validate="one_to_one")
    merged = merged.rename(columns={"txId": "transaction_id", "Time step": "time_step"})
    return merged


def label_distribution(frame: pd.DataFrame) -> dict[str, int]:
    """Return counts for every published label, including absent classes."""
    if "label" not in frame:
        raise ValueError("DataFrame must contain a 'label' column")
    valid = {"licit", "illicit", "unknown"}
    if frame["label"].isna().any() or not frame["label"].isin(valid).all():
        raise ValueError("Labels must be licit, illicit, or unknown with no missing values")
    counts = frame["label"].value_counts()
    return {name: int(counts.get(name, 0)) for name in ("licit", "illicit", "unknown")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=DEFAULT_DATA_DIR / "txs_features.csv")
    parser.add_argument("--classes", type=Path, default=DEFAULT_DATA_DIR / "txs_classes.csv")
    parser.add_argument("--output", type=Path, default=METRICS_DIR / "elliptic_labels.json")
    args = parser.parse_args(argv)

    frame = load_elliptic(args.features, args.classes)
    distribution = label_distribution(frame)
    result = {
        "dataset": "Elliptic++ transactions",
        "source": SOURCE_URL,
        "labels": {"1": "illicit", "2": "licit", "3": "unknown"},
        "row_count": int(len(frame)),
        "label_counts": distribution,
        "features_file": args.features.name,
        "classes_file": args.classes.name,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for name, count in distribution.items():
        print(f"{name}: {count}")
    print(f"Saved label distribution to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
