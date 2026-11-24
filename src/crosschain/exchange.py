"""Shared centralized exchange counterparty evidence for wallet linking."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import pandas as pd


_EXCHANGE_WORD = re.compile(r"\bexchange\b", re.IGNORECASE)
_NON_EXCHANGE_ROLE = re.compile(
    r"\b(?:router|bridge|protocol|aggregator|lending|vault|pool|"
    r"delegate|conduit|escrow|mint(?:ing)?|burn)\b",
    re.IGNORECASE,
)


def _exchange_name(value: Any) -> str | None:
    """Return a normalized label only when it explicitly names an exchange."""
    if not isinstance(value, str):
        return None
    name = value.strip()
    if not name or not _EXCHANGE_WORD.search(name) or _NON_EXCHANGE_ROLE.search(name):
        return None
    return name.casefold()


def _candidate_rows(
    transactions: pd.DataFrame, chain: str, wallet: str
) -> pd.DataFrame:
    """Select fungible/native transfers touching a candidate on its chain."""
    required = {"chain", "from_addr", "to_addr", "kind"}
    if transactions is None or not required.issubset(transactions.columns):
        return pd.DataFrame(columns=sorted(required))

    rows = transactions.loc[
        transactions["chain"].eq(chain)
        & transactions["kind"].isin(("native", "token"))
    ]
    if chain == "ethereum":
        sender = rows["from_addr"].astype("string").str.lower()
        recipient = rows["to_addr"].astype("string").str.lower()
        target = wallet.lower()
    else:
        sender = rows["from_addr"].astype("string")
        recipient = rows["to_addr"].astype("string")
        target = wallet
    return rows.loc[sender.eq(target) | recipient.eq(target)]


def _exchange_counterparties(
    transactions: pd.DataFrame,
    chain: str,
    wallet: str,
    protocols: Mapping[str, Any],
) -> set[str]:
    rows = _candidate_rows(transactions, chain, wallet)
    if rows.empty:
        return set()

    # Ethereum addresses are normalized to lowercase in the shared schema.
    counterparties = pd.concat(
        [rows.loc[rows["from_addr"].notna(), "from_addr"],
         rows.loc[rows["to_addr"].notna(), "to_addr"]],
        ignore_index=True,
    ).dropna().astype(str)
    if chain == "ethereum":
        counterparties = counterparties.str.lower()
        address = wallet.lower()
    else:
        address = wallet

    names: set[str] = set()
    for counterparty in counterparties:
        if counterparty == address:
            continue
        name = _exchange_name(protocols.get(counterparty))
        if name is not None:
            names.add(name)
    return names


def exchange_score(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    protocols: Mapping[str, Any],
) -> tuple[float, dict[str, Any]]:
    """Score shared explicitly labeled exchange counterparties (maximum 0.25)."""
    labels = protocols if isinstance(protocols, Mapping) else {}
    eth_names = _exchange_counterparties(
        transactions, "ethereum", eth_wallet, labels
    )
    tron_names = _exchange_counterparties(transactions, "tron", tron_wallet, labels)
    union = eth_names | tron_names
    shared_names = sorted(eth_names & tron_names)
    score = 0.25 * len(shared_names) / len(union) if union else 0.0
    evidence = {
        "shared_names": shared_names,
        "ethereum_exchange_count": len(eth_names),
        "tron_exchange_count": len(tron_names),
    }
    return score, evidence
