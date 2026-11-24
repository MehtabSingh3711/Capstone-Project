import pandas as pd
import pytest

from src.crosschain.exchange import exchange_score


def _tx(chain, sender, recipient, kind="native"):
    return {"chain": chain, "from_addr": sender, "to_addr": recipient, "kind": kind}


def test_shared_exchange_counts_both_transfer_directions_and_normalizes_names():
    transactions = pd.DataFrame(
        [
            _tx("ethereum", "0xeth", "0xexchange"),
            _tx("tron", "TExchange", "Ttron"),
        ]
    )
    protocols = {
        "0xexchange": "  Acme EXCHANGE  ",
        "TExchange": "acme exchange",
    }

    score, evidence = exchange_score(transactions, "0xETH", "Ttron", protocols)

    assert score == pytest.approx(0.25)
    assert evidence == {
        "shared_names": ["acme exchange"],
        "ethereum_exchange_count": 1,
        "tron_exchange_count": 1,
    }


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
