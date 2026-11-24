"""Shared centralized exchange counterparty evidence for wallet linking."""

from __future__ import annotations

import re
from collections.abc import Mapping
from math import log
from typing import Any

import pandas as pd


_EXCHANGE_WORD = re.compile(r"\bexchange\b", re.IGNORECASE)
_NON_EXCHANGE_ROLE = re.compile(
    r"\b(?:router|bridge|protocol|aggregator|lending|vault|pool|"
    r"delegate|conduit|escrow|mint(?:ing)?|burn)\b",
    re.IGNORECASE,
)
_WEIGHTING_DEFINITION = (
    "weighted Jaccard over normalized exchange labels; N is the number of "
    "distinct (chain, wallet) entities in reference transactions that interact "
    "with at least one labeled exchange, and n_e is the number of those "
    "entities interacting with exchange e; w_e=log((N+1)/(n_e+1))"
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


def _reference_exchange_wallets(
    transactions: pd.DataFrame, protocols: Mapping[str, Any]
) -> dict[str, set[tuple[str, str]]]:
    """Map each labeled exchange to distinct chain-scoped interacting wallets."""
    required = {"chain", "from_addr", "to_addr", "kind"}
    if transactions is None or not required.issubset(transactions.columns):
        return {}

    by_exchange: dict[str, set[tuple[str, str]]] = {}
    rows = transactions.loc[
        transactions["chain"].isin(("ethereum", "tron"))
        & transactions["kind"].isin(("native", "token"))
    ]
    for chain, sender, recipient in rows[
        ["chain", "from_addr", "to_addr"]
    ].itertuples(index=False, name=None):
        if pd.isna(sender) or pd.isna(recipient):
            continue
        sender, recipient = str(sender), str(recipient)
        if chain == "ethereum":
            sender, recipient = sender.lower(), recipient.lower()
        for exchange_addr, wallet_addr in ((sender, recipient), (recipient, sender)):
            value = protocols.get(exchange_addr)
            if value is None and chain == "ethereum":
                value = next(
                    (
                        label
                        for key, label in protocols.items()
                        if isinstance(key, str) and key.lower() == exchange_addr
                    ),
                    None,
                )
            name = _exchange_name(value)
            if name is not None and wallet_addr != exchange_addr:
                by_exchange.setdefault(name, set()).add((str(chain), wallet_addr))
    return by_exchange


def exchange_score(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    protocols: Mapping[str, Any],
) -> tuple[float, dict[str, Any]]:
    """Return weighted Jaccard evidence for shared labeled exchanges."""
    labels = protocols if isinstance(protocols, Mapping) else {}
    eth_names = _exchange_counterparties(
        transactions, "ethereum", eth_wallet, labels
    )
    tron_names = _exchange_counterparties(transactions, "tron", tron_wallet, labels)
    union = eth_names | tron_names
    shared_names = sorted(eth_names & tron_names)
    reference_wallets = _reference_exchange_wallets(transactions, labels)
    observed_wallets = set().union(*reference_wallets.values()) if reference_wallets else set()
    reference_count = len(observed_wallets)
    weights = {
        name: log((reference_count + 1) / (len(wallets) + 1))
        for name, wallets in reference_wallets.items()
    }
    weighted_intersection = sum(weights.get(name, 0.0) for name in shared_names)
    weighted_union = sum(weights.get(name, 0.0) for name in union)
    score = weighted_intersection / weighted_union if weighted_union > 0.0 else 0.0
    evidence = {
        "shared_names": shared_names,
        "ethereum_exchange_count": len(eth_names),
        "tron_exchange_count": len(tron_names),
        "reference_wallet_count": reference_count,
        "exchange_wallet_counts": {
            name: len(wallets) for name, wallets in sorted(reference_wallets.items())
        },
        "weighted_intersection": weighted_intersection,
        "weighted_union": weighted_union,
        "weighting_definition": _WEIGHTING_DEFINITION,
    }
    return score, evidence
