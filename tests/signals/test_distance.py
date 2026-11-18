import math

import pandas as pd
import pytest

from src.signals.distance import DEFAULT_MAX_HOPS, compute_distance


def _transactions(edges):
    return pd.DataFrame(
        [{"chain": chain, "from_addr": source, "to_addr": target} for chain, source, target in edges]
    )


def _bad(rows):
    return pd.DataFrame(rows, columns=["wallet", "chain", "source"])


def test_distance_is_chain_local_and_canonicalizes_ethereum_addresses():
    transactions = _transactions(
        [
            ("ethereum", "0xA", "0xB"),
            ("tron", "T1", "T2"),
        ]
    )
    known_bad = _bad([{"wallet": "0xb", "chain": "ethereum", "source": "public"}])

    result = compute_distance(transactions, known_bad)

    assert result.loc[("0xa", "ethereum"), "distance_to_known_bad"] == 1
    assert result.loc[("0xa", "ethereum"), "distance_risk"] == pytest.approx(math.exp(-1))
    assert result.loc[("T2", "tron"), "distance_to_known_bad"] == DEFAULT_MAX_HOPS + 1
    assert result.loc[("T2", "tron"), "distance_risk"] == 0


def test_seed_wallet_has_zero_hops_and_risk_one():
    result = compute_distance(
        _transactions([("ethereum", "0xA", "0xB")]),
        _bad([{"wallet": "0xA", "chain": "ethereum", "source": "ofac"}]),
    )

    assert result.loc[("0xa", "ethereum"), "distance_to_known_bad"] == 0
    assert result.loc[("0xa", "ethereum"), "distance_risk"] == 1


def test_cap_and_unreachable_wallets_have_zero_risk():
    transactions = _transactions(
        [("tron", "T0", "T1"), ("tron", "T1", "T2"), ("tron", "T2", "T3")]
    )
    result = compute_distance(
        transactions,
        _bad([{"wallet": "T3", "chain": "tron", "source": "public"}]),
        max_hops=2,
    )

    assert result.loc[("T0", "tron"), "distance_to_known_bad"] == 3
    assert result.loc[("T0", "tron"), "distance_risk"] == 0
    assert result.loc[("T1", "tron"), "distance_to_known_bad"] == 2
    assert result.loc[("T1", "tron"), "distance_risk"] == pytest.approx(math.exp(-2))


def test_empty_graph_returns_empty_nonnull_contract():
    result = compute_distance(pd.DataFrame(columns=["chain", "from_addr", "to_addr"]), _bad([]))

    assert result.empty
    assert result.index.names == ["wallet", "chain"]
    assert list(result.columns) == ["distance_to_known_bad", "distance_risk"]
    assert result.notna().all().all()


def test_disconnected_component_is_unreachable_and_null_recipient_is_omitted():
    transactions = _transactions([("ethereum", "0x1", "0x2"), ("ethereum", "0x3", None)])
    result = compute_distance(
        transactions,
        _bad([{"wallet": "0x2", "chain": "ethereum", "source": "public"}]),
    )

    assert ("0x3", "ethereum") in result.index
    assert (None, "ethereum") not in result.index
    assert result.loc[("0x3", "ethereum"), "distance_to_known_bad"] == DEFAULT_MAX_HOPS + 1
    assert result.loc[("0x3", "ethereum"), "distance_risk"] == 0
