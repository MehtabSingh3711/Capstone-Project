import math

import pandas as pd

from src.crosschain.funding import funding_score


def transactions(rows):
    defaults = {
        "chain": "ethereum",
        "tx_hash": "0xabc",
        "ts_utc": pd.Timestamp("2025-01-01", tz="UTC"),
        "from_addr": "0xsource",
        "to_addr": "0xeth",
        "asset": "ETH",
        "amount": 1,
        "token_contract": None,
        "kind": "native",
        "nft_token_id": None,
        "block": 1,
    }
    return pd.DataFrame([{**defaults, **row} for row in rows])


def link(**overrides):
    row = {
        "chain": "ethereum",
        "tx_hash": "0xabc",
        "wallet": "0xeth",
        "counterpart_chain": "tron",
        "counterpart_wallet": "TTron",
        "protocol": "Verified Bridge",
        "source_url": "https://example.org/bridge-record",
        "verified": True,
    }
    return {**row, **overrides}


def test_verified_link_matches_transaction_on_either_source_chain():
    eth_tx = transactions([{"from_addr": "0xeth", "to_addr": "0xother"}])
    score, evidence = funding_score(
        eth_tx, "0xETH", "TTron", pd.DataFrame([link()]), {}
    )
    assert score == 1.0
    assert evidence["protocol"] == "Verified Bridge"
    assert evidence["tx_hash"] == "0xabc"
    assert evidence["source_url"] == "https://example.org/bridge-record"

    tron_tx = transactions(
        [{"chain": "tron", "tx_hash": "TRONHASH", "from_addr": "TTron", "to_addr": "TExchange"}]
    )
    reverse_link = link(
        chain="tron",
        tx_hash="tronhash",
        wallet="TTron",
        counterpart_chain="ethereum",
        counterpart_wallet="0xeth",
    )
    score, _ = funding_score(
        tron_tx, "0xeth", "TTron", pd.DataFrame([reverse_link]), {}
    )
    assert score == 1.0


def test_requires_correct_chain_wallet_pair_verified_flag_and_source_history():
    txs = transactions([{"from_addr": "0xeth", "to_addr": "0xother"}])
    for invalid in (
        link(verified=False),
        link(counterpart_chain="ethereum"),
        link(counterpart_wallet="0xother"),
        link(tx_hash="0xmissing"),
    ):
        score, _ = funding_score(txs, "0xeth", "TTron", pd.DataFrame([invalid]), {})
        assert score == 0.0

    bad_flag = link(verified="false")
    score, _ = funding_score(txs, "0xeth", "TTron", pd.DataFrame([bad_flag]), {})
    assert score == 0.0


def test_hash_must_be_scoped_to_source_chain_and_wallet():
    wrong_chain = transactions(
        [
            {"chain": "tron", "tx_hash": "0xabc", "from_addr": "0xeth", "to_addr": "TTron"},
        ]
    )
    wrong_wallet = transactions(
        [{"from_addr": "0xother", "to_addr": "0xrecipient"}]
    )
    for txs in (wrong_chain, wrong_wallet):
        score, _ = funding_score(txs, "0xeth", "TTron", pd.DataFrame([link()]), {})
        assert score == 0.0


def test_shared_exchange_infrastructure_is_context_only():
    txs = transactions(
        [
            {"from_addr": "0xexchange", "to_addr": "0xeth"},
            {"chain": "tron", "tx_hash": "trontx", "from_addr": "TExchange", "to_addr": "TTron"},
        ]
    )
    links = pd.DataFrame(columns=[
        "chain", "tx_hash", "wallet", "counterpart_chain", "counterpart_wallet",
        "protocol", "source_url", "verified",
    ])
    score, evidence = funding_score(
        txs, "0xeth", "TTron", links,
        {"0xexchange": "Example Exchange", "TExchange": "Example Exchange"},
    )
    assert score == 0.0
    assert evidence.get("exchange_context")


def test_empty_inputs_and_nft_history_return_zero():
    empty = pd.DataFrame(columns=["chain", "tx_hash", "from_addr", "to_addr", "kind"])
    assert funding_score(empty, "0xeth", "TTron", pd.DataFrame(), {})[0] == 0.0
    nft = transactions([{"kind": "nft"}])
    assert funding_score(nft, "0xeth", "TTron", pd.DataFrame([link()]), {})[0] == 0.0


def scoped_link(chain, tx_hash, recipient, **overrides):
    row = {
        "scope_id": "case-17",
        "funder_id": "corroborated-funder-1",
        "chain": chain,
        "tx_hash": tx_hash,
        "funder": "0xfunder" if chain == "ethereum" else "TFunder",
        "recipient": recipient,
        "source_url": "https://example.org/funder-record",
        "verified": True,
    }
    return {**row, **overrides}


def test_scoped_common_funder_has_discounted_score_and_counts_other_recipients():
    txs = transactions([
        {"from_addr": "0xfunder", "to_addr": "0xeth"},
        {"chain": "tron", "tx_hash": "tron-1", "from_addr": "TFunder", "to_addr": "TTron"},
        {"tx_hash": "eth-other", "from_addr": "0xfunder", "to_addr": "0xother"},
    ])
    links = pd.DataFrame([
        scoped_link("ethereum", "0xabc", "0xeth"),
        scoped_link("tron", "tron-1", "TTron"),
        scoped_link("ethereum", "eth-other", "0xother"),
    ])
    score, evidence = funding_score(
        txs, "0xeth", "TTron", pd.DataFrame(), {}, scoped_funding_links=links
    )
    assert score == 0.5 / math.log2(3)  # 0.5 / log2(2 + one other recipient)
    assert evidence["funding_available"] is True
    assert evidence["funding_evidence_type"] == "scoped_common_funder"
    assert evidence["n_other"] == 1


def test_scoped_funding_requires_verified_correlated_cross_chain_records():
    txs = transactions([
        {"from_addr": "0xfunder", "to_addr": "0xeth"},
        {"chain": "tron", "tx_hash": "tron-1", "from_addr": "TFunder", "to_addr": "TTron"},
    ])
    valid_eth = scoped_link("ethereum", "0xabc", "0xeth")
    valid_tron = scoped_link("tron", "tron-1", "TTron")
    for invalid_tron in (
        {**valid_tron, "verified": False},
        {**valid_tron, "source_url": None},
        {**valid_tron, "scope_id": "different-scope"},
        {**valid_tron, "funder_id": "different-funder"},
        {**valid_tron, "tx_hash": "missing-history"},
    ):
        score, evidence = funding_score(
            txs, "0xeth", "TTron", pd.DataFrame(), {},
            scoped_funding_links=pd.DataFrame([valid_eth, invalid_tron]),
        )
        assert score == 0.0
        assert evidence["funding_available"] is False


def test_scoped_funding_requires_exact_funder_to_recipient_transaction_direction():
    links = pd.DataFrame([
        scoped_link("ethereum", "0xabc", "0xeth"),
        scoped_link("tron", "tron-1", "TTron"),
    ])
    invalid_histories = (
        transactions([
            {"from_addr": "0xother", "to_addr": "0xeth"},
            {"chain": "tron", "tx_hash": "tron-1", "from_addr": "TFunder", "to_addr": "TTron"},
        ]),
        transactions([
            {"from_addr": "0xfunder", "to_addr": "0xeth"},
            {"chain": "tron", "tx_hash": "tron-1", "from_addr": "TTron", "to_addr": "TFunder"},
        ]),
    )
    for txs in invalid_histories:
        score, evidence = funding_score(
            txs, "0xeth", "TTron", pd.DataFrame(), {}, scoped_funding_links=links
        )
        assert score == 0.0
        assert evidence["funding_available"] is False


def test_bridge_remains_exact_and_generic_exchange_context_is_not_funding():
    txs = transactions([
        {"from_addr": "0xexchange", "to_addr": "0xeth"},
        {"chain": "tron", "tx_hash": "tron-1", "from_addr": "TExchange", "to_addr": "TTron"},
    ])
    scoped = pd.DataFrame([
        scoped_link("ethereum", "0xabc", "0xeth"),
        scoped_link("tron", "tron-1", "TTron"),
    ])
    score, evidence = funding_score(
        txs, "0xeth", "TTron", pd.DataFrame([link()]),
        {"0xexchange": "Example Exchange", "TExchange": "Example Exchange"},
        scoped_funding_links=scoped,
    )
    assert score == 1.0
    assert evidence["funding_available"] is True
    assert evidence["verified_bridge"] is True

    score, evidence = funding_score(
        txs, "0xeth", "TTron", pd.DataFrame(),
        {"0xexchange": "Example Exchange", "TExchange": "Example Exchange"},
    )
    assert score == 0.0
    assert evidence["funding_available"] is False
    assert evidence["exchange_context"]
