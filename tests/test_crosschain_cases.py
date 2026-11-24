"""Hand-built synthetic scenarios for the cross-chain pair linker."""

import pandas as pd
import pytest

from src.crosschain.linker import link_pair


ETH = "0xabc"
TRON = "T-candidate"
PROTOCOLS = {"eth-ex": "Example Exchange", "tron-ex": "Example Exchange"}


def _case(*, bridge=True, verified=True, timing=False, exchange=False):
    rows = []
    bridge_rows = []
    if bridge:
        rows.extend([
            {"chain": "ethereum", "tx_hash": "bridge-eth", "from_addr": ETH, "to_addr": "router", "kind": "token"},
            {"chain": "tron", "tx_hash": "bridge-tron", "from_addr": TRON, "to_addr": "router-t", "kind": "token"},
        ])
        bridge_rows.append({"chain": "ethereum", "tx_hash": "bridge-eth", "wallet": ETH,
                            "counterpart_chain": "tron", "counterpart_wallet": TRON,
                            "protocol": "Bridge", "source_url": "https://example.test/bridge",
                            "verified": verified})
    if timing:
        for chain, wallet, prefix in (("ethereum", ETH, "e"), ("tron", TRON, "t")):
            for index, day in enumerate((0, 1, 2)):
                rows.append({"chain": chain, "tx_hash": f"{prefix}{index}", "from_addr": wallet,
                             "to_addr": "other", "kind": "native",
                             "ts_utc": f"2025-01-0{day + 1}T12:00:00Z"})
    if exchange:
        rows.extend([
            {"chain": "ethereum", "tx_hash": "ex-e", "from_addr": ETH, "to_addr": "eth-ex", "kind": "token"},
            {"chain": "tron", "tx_hash": "ex-t", "from_addr": TRON, "to_addr": "tron-ex", "kind": "token"},
        ])
    return pd.DataFrame(rows), pd.DataFrame(bridge_rows)


@pytest.mark.parametrize(
    "case,expected,minimum_signals,complete",
    [
        ({"bridge": True, "timing": True}, True, 2, True),
        ({"bridge": True, "timing": True}, True, 2, False),
        ({"bridge": True}, False, 1, True),
        ({"bridge": False, "timing": True, "exchange": True}, False, 0, True),
        ({"bridge": True, "verified": False, "timing": True}, False, 1, True),
    ],
    ids=["verified-bridge-complete-history", "verified-bridge-partial-history",
         "funding-only", "no-bridge-evidence", "unverified-bridge"],
)
def test_hand_built_pairs(case, expected, minimum_signals, complete):
    transactions, bridge_links = _case(**case)

    score, evidence = link_pair(
        transactions, ETH, TRON, bridge_links, PROTOCOLS,
        history_complete=complete,
    )

    assert evidence["accepted"] is expected
    assert evidence["positive_signal_count"] >= minimum_signals
    if expected:
        assert score >= 0.60
    else:
        assert score < 0.60 or evidence["positive_signal_count"] < 2 or not evidence["funding_available"]
    if expected:
        assert evidence["funding_available"] is True

