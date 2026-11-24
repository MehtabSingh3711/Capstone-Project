"""Verified bridge transfer evidence for Ethereum/TRON wallet pairs."""

from __future__ import annotations

from collections.abc import Mapping
import math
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


def _scoped_funding_evidence(
    transactions: pd.DataFrame,
    candidates: Mapping[str, str | None],
    scoped_links: pd.DataFrame | None,
) -> tuple[float, dict[str, Any]]:
    """Score explicitly corroborated common-funder evidence within one scope.

    ``funder_id`` is an asserted cross-chain identity from the corroborating
    source; addresses, labels, and shared infrastructure are never joined here.
    """
    unavailable = {"funding_available": False}
    required = {
        "scope_id", "funder_id", "chain", "tx_hash", "funder", "recipient",
        "source_url", "verified",
    }
    if not isinstance(scoped_links, pd.DataFrame) or scoped_links.empty:
        return 0.0, unavailable
    if not required.issubset(scoped_links.columns):
        return 0.0, unavailable

    tx_history: set[tuple[str, str, str, str]] = set()
    tx_columns = {"chain", "tx_hash", "from_addr", "to_addr", "kind"}
    if isinstance(transactions, pd.DataFrame) and tx_columns.issubset(transactions.columns):
        for row in transactions.itertuples(index=False):
            values = row._asdict()
            chain = _chain(values.get("chain"))
            tx_hash = _text(values.get("tx_hash"))
            if chain not in candidates or _chain(values.get("kind")) == "nft" or not tx_hash:
                continue
            sender = _wallet(values.get("from_addr"), chain)
            recipient = _wallet(values.get("to_addr"), chain)
            if sender and recipient:
                tx_history.add((chain, tx_hash.casefold(), sender, recipient))

    valid_rows: list[dict[str, str]] = []
    for row in scoped_links.itertuples(index=False):
        values = row._asdict()
        chain = _chain(values.get("chain"))
        scope_id = _text(values.get("scope_id"))
        funder_id = _text(values.get("funder_id"))
        tx_hash = _text(values.get("tx_hash"))
        source_url = _text(values.get("source_url"))
        funder = _wallet(values.get("funder"), chain)
        recipient = _wallet(values.get("recipient"), chain)
        if (
            chain not in candidates or not scope_id or not funder_id or not tx_hash
            or not source_url or not funder or not recipient
            or not _verified(values.get("verified"))
            or (chain, tx_hash.casefold(), funder, recipient) not in tx_history
        ):
            continue
        valid_rows.append({
            "scope_id": scope_id,
            "funder_id": funder_id,
            "chain": chain,
            "funder": funder,
            "recipient": recipient,
            "tx_hash": tx_hash,
            "source_url": source_url,
        })

    scopes: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in valid_rows:
        scopes.setdefault((row["scope_id"], row["funder_id"]), []).append(row)

    admissible = []
    for (scope_id, funder_id), rows in scopes.items():
        has_eth = any(r["chain"] == "ethereum" and r["recipient"] == candidates["ethereum"] for r in rows)
        has_tron = any(r["chain"] == "tron" and r["recipient"] == candidates["tron"] for r in rows)
        if not has_eth or not has_tron:
            continue
        recipients = {(r["chain"], r["recipient"]) for r in rows}
        candidates_in_scope = {
            ("ethereum", candidates["ethereum"]), ("tron", candidates["tron"])
        }
        n_other = len(recipients - candidates_in_scope)
        score = 0.5 / math.log2(2 + n_other)
        admissible.append((score, scope_id, funder_id, n_other, rows))

    if not admissible:
        return 0.0, unavailable
    score, scope_id, funder_id, n_other, rows = sorted(
        admissible, key=lambda item: (-item[0], item[1], item[2])
    )[0]
    return score, {
        "funding_available": True,
        "funding_evidence_type": "scoped_common_funder",
        "scope_id": scope_id,
        "funder_id": funder_id,
        "n_other": n_other,
        "funder_source_urls": sorted({r["source_url"] for r in rows}),
    }


def funding_score(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    bridge_links: pd.DataFrame,
    protocols: Mapping[str, str],
    scoped_funding_links: pd.DataFrame | None = None,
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
        "funding_available": False,
        "exchange_context": _exchange_context(transactions, candidates, protocols or {}),
    }

    def scoped_fallback() -> tuple[float, dict[str, Any]]:
        score, scoped = _scoped_funding_evidence(
            transactions, candidates, scoped_funding_links
        )
        evidence.update(scoped)
        return score, evidence

    if not isinstance(bridge_links, pd.DataFrame) or bridge_links.empty:
        return scoped_fallback()

    required_links = {
        "chain", "tx_hash", "wallet", "counterpart_chain",
        "counterpart_wallet", "protocol", "source_url", "verified",
    }
    if not required_links.issubset(bridge_links.columns):
        return scoped_fallback()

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
                "funding_available": True,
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

    return scoped_fallback()
