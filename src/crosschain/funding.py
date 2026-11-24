"""Verified bridge transfer evidence for Ethereum/TRON wallet pairs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd


def _text(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return str(value).strip()


def _chain(value: Any) -> str | None:
    text = _text(value)
    return text.lower() if text else None


def _wallet(value: Any, chain: str | None) -> str | None:
    text = _text(value)
    if not text:
        return None
    return text.lower() if chain == "ethereum" else text


def _verified(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or pd.isna(value):
        return False
    return str(value).strip().casefold() in {"true", "1", "yes", "y"}


def _exchange_context(
    transactions: pd.DataFrame,
    candidates: Mapping[str, str],
    protocols: Mapping[str, str],
) -> list[dict[str, str]]:
    context: set[tuple[str, str, str, str]] = set()
    if not isinstance(transactions, pd.DataFrame) or transactions.empty:
        return []
    required = {"chain", "from_addr", "to_addr", "kind"}
    if not required.issubset(transactions.columns):
        return []

    label_by_address: dict[str, str] = {}
    for address, name in protocols.items():
        if address is None or name is None:
            continue
        address_text = str(address).strip()
        label = str(name).strip()
        if address_text and label:
            label_by_address[address_text] = label
            label_by_address[address_text.lower()] = label
    for row in transactions.itertuples(index=False):
        values = row._asdict()
        chain = _chain(values.get("chain"))
        if chain not in candidates or _chain(values.get("kind")) == "nft":
            continue
        sender = _wallet(values.get("from_addr"), chain)
        recipient = _wallet(values.get("to_addr"), chain)
        candidate = candidates[chain]
        label = label_by_address.get(sender or "") or label_by_address.get((sender or "").lower())
        if recipient == candidate and label and "exchange" in label.casefold():
            context.add((chain, candidate, sender or "", label))
    return [
        {"chain": chain, "wallet": wallet, "sender": sender, "name": name}
        for chain, wallet, sender, name in sorted(context)
    ]


def funding_score(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    bridge_links: pd.DataFrame,
    protocols: Mapping[str, str],
) -> tuple[float, dict[str, Any]]:
    """Score a candidate pair using a verified public bridge transfer record.

    A bridge row must identify the two candidates on opposite chains, be marked
    verified, and have its source transaction present in normalized history
    involving the source wallet. Ethereum address comparisons are case-folded;
    TRON addresses retain their case. Exchange labels are included only as
    incoming-transfer context and never affect the score.
    """
    candidates = {
        "ethereum": _wallet(eth_wallet, "ethereum"),
        "tron": _wallet(tron_wallet, "tron"),
    }
    evidence: dict[str, Any] = {
        "verified_bridge": False,
        "exchange_context": _exchange_context(transactions, candidates, protocols or {}),
    }
    if not isinstance(bridge_links, pd.DataFrame) or bridge_links.empty:
        return 0.0, evidence

    required_links = {
        "chain", "tx_hash", "wallet", "counterpart_chain",
        "counterpart_wallet", "protocol", "source_url", "verified",
    }
    if not required_links.issubset(bridge_links.columns):
        return 0.0, evidence

    history: set[tuple[str, str, str]] = set()
    required_txs = {"chain", "tx_hash", "from_addr", "to_addr", "kind"}
    if isinstance(transactions, pd.DataFrame) and required_txs.issubset(transactions.columns):
        for row in transactions.itertuples(index=False):
            values = row._asdict()
            chain = _chain(values.get("chain"))
            if chain not in candidates or _chain(values.get("kind")) == "nft":
                continue
            tx_hash = _text(values.get("tx_hash"))
            if not tx_hash:
                continue
            sender = _wallet(values.get("from_addr"), chain)
            recipient = _wallet(values.get("to_addr"), chain)
            for wallet in (sender, recipient):
                if wallet:
                    history.add((chain, tx_hash.casefold(), wallet))

    for row in bridge_links.itertuples(index=False):
        values = row._asdict()
        if not _verified(values.get("verified")):
            continue
        source_chain = _chain(values.get("chain"))
        target_chain = _chain(values.get("counterpart_chain"))
        if source_chain not in candidates or target_chain not in candidates:
            continue
        if source_chain == target_chain:
            continue
        source_wallet = _wallet(values.get("wallet"), source_chain)
        target_wallet = _wallet(values.get("counterpart_wallet"), target_chain)
        if source_wallet != candidates[source_chain] or target_wallet != candidates[target_chain]:
            continue
        tx_hash = _text(values.get("tx_hash"))
        source_url = _text(values.get("source_url"))
        if (
            not tx_hash
            or not source_url
            or (source_chain, tx_hash.casefold(), source_wallet) not in history
        ):
            continue

        evidence.update(
            {
                "verified_bridge": True,
                "protocol": _text(values.get("protocol")),
                "tx_hash": tx_hash,
                "source_url": source_url,
                "source_chain": source_chain,
                "source_wallet": source_wallet,
                "counterpart_chain": target_chain,
                "counterpart_wallet": target_wallet,
            }
        )
        return 1.0, evidence

    return 0.0, evidence
