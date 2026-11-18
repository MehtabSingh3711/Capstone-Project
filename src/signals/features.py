"""Build and persist the combined per-wallet feature table."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd

from src.config import KNOWN_BAD_DATA_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR
from src.ingest.normalize import normalize_ethereum, normalize_tron
from src.signals.connectivity import compute_connectivity
from src.signals.distance import compute_distance
from src.signals.speed import compute_speed


FEATURE_PATH = PROCESSED_DATA_DIR / "wallet_features.parquet"


def build_features(transactions: pd.DataFrame, known_bad: pd.DataFrame) -> pd.DataFrame:
    """Combine signal frames after requiring identical wallet-chain coverage."""
    connectivity = compute_connectivity(transactions)
    speed_input = transactions.rename(
        columns={"from_addr": "from_address", "to_addr": "to_address", "ts_utc": "timestamp"}
    )
    speed = compute_speed(speed_input)
    distance = compute_distance(transactions, known_bad)
    indexes = [frame.index for frame in (connectivity, speed, distance)]
    if any(not index.is_unique for index in indexes):
        raise ValueError("signal outputs must have unique wallet-chain keys")
    if any(not indexes[0].equals(index) for index in indexes[1:]):
        raise ValueError("connectivity, speed, and distance wallet-chain indexes must agree")
    result = pd.concat([connectivity, speed, distance], axis=1)
    if result.isna().any().any():
        raise ValueError("combined features contain missing signal values")
    return result.sort_index()


def _load_transactions() -> pd.DataFrame:
    frames = []
    for chain, normalizer in (("tron", normalize_tron), ("ethereum", normalize_ethereum)):
        for path in sorted((RAW_DATA_DIR / chain).glob("*.json")):
            with path.open(encoding="utf-8") as stream:
                frames.append(normalizer(json.load(stream)))
    if not frames:
        raise FileNotFoundError(f"No cached transaction JSON found under {RAW_DATA_DIR}")
    return pd.concat(frames, ignore_index=True).drop_duplicates().reset_index(drop=True)


def main() -> None:
    transactions = _load_transactions()
    known_bad = pd.read_csv(KNOWN_BAD_DATA_DIR / "known_bad.csv")
    features = build_features(transactions, known_bad)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PROCESSED_DATA_DIR, suffix=".parquet", delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        features.to_parquet(temp_path)
        temp_path.replace(FEATURE_PATH)
    finally:
        temp_path.unlink(missing_ok=True)
    counts = features.index.get_level_values("chain").value_counts().to_dict()
    print(f"Wrote {len(features)} wallet-chain rows to {FEATURE_PATH}; per-chain={counts}")


if __name__ == "__main__":
    main()
