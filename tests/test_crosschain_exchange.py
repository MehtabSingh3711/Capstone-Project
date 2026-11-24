import pandas as pd
import pytest
from math import log

from src.crosschain.exchange import exchange_score


def _tx(chain, sender, recipient, kind="native"):
    return {"chain": chain, "from_addr": sender, "to_addr": recipient, "kind": kind}


def test_shared_exchange_counts_both_transfer_directions_and_normalizes_names():
    transactions = pd.DataFrame(
        [
            _tx("ethereum", "0xeth", "0xexchange"),
            _tx("tron", "TExchange", "Ttron"),
            _tx("ethereum", "0xother", "0xotherexchange"),
        ]
    )
    protocols = {
        "0xexchange": "  Acme EXCHANGE  ",
        "TExchange": "acme exchange",
        "0xotherexchange": "Other Exchange",
    }

    score, evidence = exchange_score(transactions, "0xETH", "Ttron", protocols)

    assert score == pytest.approx(1.0)
    assert evidence["shared_names"] == ["acme exchange"]
    assert evidence["ethereum_exchange_count"] == 1
    assert evidence["tron_exchange_count"] == 1
    assert evidence["reference_wallet_count"] == 3
    assert evidence["weighting_definition"]


def test_weighted_jaccard_uses_distinct_chain_wallets_and_exchange_frequency():
    transactions = pd.DataFrame(
        [
            _tx("ethereum", "0xeth", "0xrare"),
            _tx("tron", "Ttron", "Trare"),
            _tx("ethereum", "0xother", "0xcommon"),
            _tx("tron", "Tother", "Tcommon"),
        ]
    )
    protocols = {
        "0xrare": "Rare Exchange",
        "Trare": "Rare Exchange",
        "0xcommon": "Common Exchange",
        "Tcommon": "Common Exchange",
    }

    score, evidence = exchange_score(
        transactions, "0xeth", "Ttron", protocols
    )

    # N=4 chain-wallets; rare n=2 and common n=2, yielding the same weights.
    assert score == pytest.approx(1.0)
    assert evidence["reference_wallet_count"] == 4
    assert evidence["exchange_wallet_counts"] == {
        "common exchange": 2,
        "rare exchange": 2,
    }


def test_rare_shared_exchange_gets_more_weight_than_common_one_sided_exchange():
    transactions = pd.DataFrame(
        [
            _tx("ethereum", "0xeth", "0xrare"),
            _tx("tron", "Ttron", "Trare"),
            _tx("ethereum", "0xeth", "0xcommon"),
            _tx("ethereum", "0xother", "0xcommon"),
            _tx("tron", "Tother1", "Tcommon"),
            _tx("tron", "Tother2", "Tcommon"),
        ]
    )
    protocols = {
        "0xrare": "Rare Exchange",
        "Trare": "Rare Exchange",
        "0xcommon": "Common Exchange",
        "Tcommon": "Common Exchange",
    }

    score, evidence = exchange_score(
        transactions, "0xeth", "Ttron", protocols
    )

    rare_weight = log(6 / 3)
    common_weight = log(6 / 5)
    assert score == pytest.approx(rare_weight / (rare_weight + common_weight))
    assert evidence["reference_wallet_count"] == 5
    assert evidence["exchange_wallet_counts"]["rare exchange"] == 2
    assert evidence["exchange_wallet_counts"]["common exchange"] == 4


def test_union_jaccard_caps_score_and_ignores_non_exchange_roles():
    transactions = pd.DataFrame(
        [
            _tx("ethereum", "0xeth", "0xa"),
            _tx("ethereum", "0xrouter", "0xeth"),
            _tx("tron", "Ttron", "Tb"),
            _tx("tron", "Ttron", "Tbridge"),
            _tx("ethereum", "0xeth", "0xnft", kind="nft"),
        ]
    )
    protocols = {
        "0xa": "Acme Exchange",
        "Tb": "Other Exchange",
        "0xrouter": "Acme Exchange Router",
        "Tbridge": "Acme Bridge Exchange",
        "0xnft": "Acme Exchange",
    }

    score, evidence = exchange_score(transactions, "0xeth", "Ttron", protocols)

    assert score == pytest.approx(0.0)
    assert evidence["shared_names"] == []
    assert evidence["ethereum_exchange_count"] == 1
    assert evidence["tron_exchange_count"] == 1


@pytest.mark.parametrize(
    "transactions,protocols",
    [
        (pd.DataFrame(), {}),
        (pd.DataFrame([{"chain": "ethereum"}]), {}),
        (pd.DataFrame([_tx("ethereum", "0xeth", "0xbad")]), {"0xbad": None}),
        (pd.DataFrame([_tx("ethereum", "0xeth", "0xbad")]), {"0xbad": {"name": "Acme Exchange"}}),
        (pd.DataFrame([_tx("ethereum", "0xeth", "0xbad")]), {"0xbad": "   "}),
    ],
)
def test_missing_or_malformed_metadata_produces_zero(transactions, protocols):
    score, evidence = exchange_score(transactions, "0xeth", "Ttron", protocols)

    assert score == 0.0
    assert evidence["shared_names"] == []
    assert evidence["ethereum_exchange_count"] == 0
    assert evidence["tron_exchange_count"] == 0


def test_empty_history_and_missing_protocol_mapping_are_zero():
    score, evidence = exchange_score(None, "0xeth", "Ttron", None)

    assert score == 0.0
    assert evidence["shared_names"] == []
