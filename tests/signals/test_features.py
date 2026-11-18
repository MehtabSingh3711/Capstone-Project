import pandas as pd
import pytest

from src.signals.features import build_features


def test_build_features_preserves_same_address_on_distinct_chains():
    transactions = pd.DataFrame(
        [
            ("ethereum", "a", "b", "2025-01-01T00:00:00Z", 10, "ETH"),
            ("ethereum", "b", "a", "2025-01-01T00:00:10Z", 10, "ETH"),
            ("tron", "a", "b", "2025-01-01T00:00:00Z", 10, "TRX"),
        ],
        columns=["chain", "from_addr", "to_addr", "ts_utc", "amount", "asset"],
    )
    known_bad = pd.DataFrame({"wallet": ["b"], "chain": ["ethereum"]})

    result = build_features(transactions, known_bad)

    assert result.index.names == ["wallet", "chain"]
    assert len(result) == 4
    assert ("a", "ethereum") in result.index
    assert ("a", "tron") in result.index
    assert not result.isna().any().any()


def test_build_features_rejects_incomplete_signal_coverage(monkeypatch):
    import src.signals.features as features

    frame = pd.DataFrame({"chain": ["ethereum"], "from_addr": ["a"], "to_addr": ["b"]})
    expected = pd.MultiIndex.from_tuples([("a", "ethereum"), ("b", "ethereum")], names=["wallet", "chain"])
    monkeypatch.setattr(features, "compute_connectivity", lambda _: pd.DataFrame(index=expected))
    monkeypatch.setattr(features, "compute_speed", lambda _: pd.DataFrame(index=expected[:-1]))
    monkeypatch.setattr(features, "compute_distance", lambda *_: pd.DataFrame(index=expected))

    with pytest.raises(ValueError, match="indexes must agree"):
        features.build_features(frame, pd.DataFrame(columns=["wallet", "chain"]))
