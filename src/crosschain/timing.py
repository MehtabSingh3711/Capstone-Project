"""Timestamp-based evidence for cross-chain wallet linking."""

from __future__ import annotations

import pandas as pd


WINDOW_SECONDS = 60 * 60


def _outgoing_times(transactions: pd.DataFrame, chain: str, wallet: str) -> list[pd.Timestamp]:
    required = {"chain", "tx_hash", "ts_utc", "from_addr", "kind"}
    if transactions.empty or not required.issubset(transactions.columns):
        return []

    sender_matches = transactions["from_addr"] == wallet
    if chain == "ethereum":
        sender_matches = (
            transactions["from_addr"].astype("string").str.lower()
            == str(wallet).lower()
        )
    rows = transactions.loc[
        (transactions["chain"] == chain)
        & sender_matches
        & transactions["kind"].isin(("native", "token")),
        ["tx_hash", "ts_utc"],
    ].copy()
    if rows.empty:
        return []

    rows["ts_utc"] = pd.to_datetime(rows["ts_utc"], utc=True, errors="coerce")
    rows = rows.dropna(subset=["tx_hash", "ts_utc"])
    rows = rows.loc[rows["tx_hash"].astype(str).str.strip().ne("")]
    rows = rows.drop_duplicates(subset="tx_hash", keep="first")
    return sorted(rows["ts_utc"].tolist())


def timing_score(
    transactions: pd.DataFrame, eth_wallet: str, tron_wallet: str
) -> tuple[float, dict[str, int]]:
    """Score paired outgoing activity timestamps within a one-hour window.

    Events are unique transaction hashes per chain. Invalid timestamps, NFT
    rows, and rows without a usable transaction hash are excluded.
    """
    eth_times = _outgoing_times(transactions, "ethereum", eth_wallet)
    tron_times = _outgoing_times(transactions, "tron", tron_wallet)
    matches = 0
    eth_index = tron_index = 0

    while eth_index < len(eth_times) and tron_index < len(tron_times):
        delta_seconds = (eth_times[eth_index] - tron_times[tron_index]).total_seconds()
        if abs(delta_seconds) <= WINDOW_SECONDS:
            matches += 1
            eth_index += 1
            tron_index += 1
        elif delta_seconds < 0:
            # Ethereum event is too early to match this or any later TRON event.
            eth_index += 1
        else:
            # TRON event is too early to match this or any later Ethereum event.
            tron_index += 1

    total_events = len(eth_times) + len(tron_times)
    score = 2.0 * matches / total_events if matches >= 2 and total_events else 0.0
    evidence = {
        "ethereum_events": len(eth_times),
        "tron_events": len(tron_times),
        "matches": matches,
        "window_seconds": WINDOW_SECONDS,
    }
    return float(score), evidence
