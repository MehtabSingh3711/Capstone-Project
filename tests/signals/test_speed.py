import pandas as pd

from src.signals.speed import compute_speed


def _tx(rows):
    return pd.DataFrame(rows, columns=["from_address", "to_address", "chain", "asset", "amount", "timestamp", "is_nft"])


def test_fifo_partial_lots_average_and_matched_outflow_count():
    tx = _tx([
        ("a", "w", "eth", "coin", "2.0", "2024-01-01T00:00:00Z", False),
        ("b", "w", "eth", "coin", "3.0", "2024-01-01T00:00:10Z", False),
        ("w", "c", "eth", "coin", "4.0", "2024-01-01T00:00:20Z", False),
    ])
    got = compute_speed(tx).loc[("w", "eth")]
    # 2 units aged 20s and 2 units aged 10s; one outflow matched.
    assert got.avg_hold_seconds == 15.0
    assert got.matched_outflow_count == 1
    assert bool(got.unusually_fast)


def test_unmatched_outflow_no_outflow_assets_chains_and_nft_are_distinct():
    tx = _tx([
        ("w", "x", "eth", "coin", "5", "2024-01-01T00:00:00Z", False),
        ("w", "x", "tron", "coin", "5", "2024-01-01T00:00:00Z", False),
        ("a", "w", "eth", "other", "5", "2024-01-01T00:00:00Z", False),
        ("w", "x", "eth", "coin", "1", "2024-01-01T00:00:01Z", False),
        ("a", "w", "eth", "coin", "99", "2024-01-01T00:00:02Z", True),
    ])
    got = compute_speed(tx)
    assert got.loc[("w", "eth"), "matched_outflow_count"] == 0
    assert got.loc[("w", "eth"), "avg_hold_seconds"] == 0
    assert not got.loc[("w", "eth"), "unusually_fast"]
    assert got.loc[("w", "tron"), "matched_outflow_count"] == 0
    assert got.loc[("w", "eth"), "avg_hold_seconds"] == 0  # other-asset deposit cannot fund coin spend


def test_future_funding_does_not_match_and_includes_endpoint_union():
    tx = _tx([
        ("w", "x", "eth", "native", "1", "2024-01-01T00:00:00Z", False),
        ("a", "w", "eth", "native", "1", "2024-01-01T00:00:10Z", False),
    ])
    got = compute_speed(tx)
    assert set(got.index) == {("w", "eth"), ("x", "eth"), ("a", "eth")}
    assert got.loc[("w", "eth"), "matched_outflow_count"] == 0
    assert got.loc[("w", "eth"), "avg_hold_seconds"] == 0


def test_more_than_two_hundred_wallets_and_no_outflow():
    tx = _tx([
        (f"source{i}", f"wallet{i}", "eth", "coin", "1", f"2024-01-01T00:00:{i % 60:02d}Z", False)
        for i in range(225)
    ])
    got = compute_speed(tx)
    assert len(got) == 450
    assert (got["matched_outflow_count"] == 0).all()


def test_self_transfer_and_invalid_amounts_are_ignored():
    tx = _tx([
        ("w", "w", "eth", "coin", "10", "2024-01-01T00:00:00Z", False),
        ("a", "w", "eth", "coin", "NaN", "2024-01-01T00:00:00Z", False),
    ])
    got = compute_speed(tx)
    assert got.loc[("w", "eth"), "matched_outflow_count"] == 0


def test_a4_kind_excludes_nft_and_contractless_assets_stay_separate():
    # A4 canonical columns: kind is authoritative, including for numeric NFT amounts.
    tx = pd.DataFrame([
        ("tron", "nft-in", "2024-01-01T00:00:00Z", "source", "w", "ART", "100", None, "nft", "1", 1),
        ("tron", "out-a", "2024-01-01T00:00:10Z", "w", "sink", "TOKEN_A", "1", None, "token", None, 2),
        ("tron", "in-b", "2024-01-01T00:00:20Z", "source", "w", "TOKEN_B", "1", None, "token", None, 3),
        ("tron", "out-b", "2024-01-01T00:00:30Z", "w", "sink", "TOKEN_A", "1", None, "token", None, 4),
    ], columns=["chain", "tx_hash", "ts_utc", "from_addr", "to_addr", "asset", "amount", "token_contract", "kind", "nft_token_id", "block"])
    got = compute_speed(tx)
    assert got.loc[("w", "tron"), "matched_outflow_count"] == 0


def test_a4_contract_identity_preserves_tron_case_and_separates_native():
    tx = pd.DataFrame([
        ("tron", "t1", "2024-01-01T00:00:00Z", "src", "w", "TKN", "1", "TAbC", "token", None, 1),
        ("tron", "t2", "2024-01-01T00:00:01Z", "w", "sink", "TKN", "1", "tabc", "token", None, 2),
        ("tron", "t3", "2024-01-01T00:00:02Z", "src", "w", "TRX", "1", None, "native", None, 3),
        ("tron", "t4", "2024-01-01T00:00:03Z", "w", "sink", "TRX", "1", None, "native", None, 4),
    ], columns=["chain", "tx_hash", "ts_utc", "from_addr", "to_addr", "asset", "amount", "token_contract", "kind", "nft_token_id", "block"])
    got = compute_speed(tx).loc[("w", "tron")]
    assert got.matched_outflow_count == 1
