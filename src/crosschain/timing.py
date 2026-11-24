"""Timestamp-based evidence for cross-chain wallet linking."""

from __future__ import annotations

import pandas as pd


WINDOW_SECONDS = 30 * 60
MIN_SHARED_WINDOW_SECONDS = 24 * 60 * 60
MIN_EVENTS_PER_WALLET = 3


def _parse_timestamp(value: object) -> pd.Timestamp:
    """Parse ISO timestamps and common Unix epoch units into UTC."""
    if pd.isna(value):
        return pd.NaT
    numeric: float | None = None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        numeric = float(value)
    elif isinstance(value, str):
        stripped = value.strip()
        try:
            numeric = float(stripped)
        except ValueError:
            pass
    if numeric is not None:
        magnitude = abs(numeric)
        unit = "s" if magnitude < 1e11 else "ms" if magnitude < 1e14 else "us" if magnitude < 1e17 else "ns"
        return pd.to_datetime(numeric, unit=unit, utc=True, errors="coerce")
    return pd.to_datetime(value, utc=True, errors="coerce")


def _outgoing_times(transactions: pd.DataFrame, chain: str, wallet: str) -> list[pd.Timestamp]:
    required = {"chain", "tx_hash", "ts_utc", "from_addr", "kind"}
    if (
        transactions is None
        or transactions.empty
        or not required.issubset(transactions.columns)
    ):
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

    rows["ts_utc"] = rows["ts_utc"].map(_parse_timestamp)
    rows = rows.dropna(subset=["tx_hash", "ts_utc"])
    rows = rows.loc[rows["tx_hash"].astype(str).str.strip().ne("")]
    rows = rows.drop_duplicates(subset="tx_hash", keep="first")
    return sorted(rows["ts_utc"].tolist())


def timing_score(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    *,
    history_complete: bool = False,
) -> tuple[float, dict[str, int | float | bool]]:
    """Score paired events in a shared observation window.

    Events are unique transaction hashes per chain. Invalid timestamps, NFT
    rows, and rows without a usable transaction hash are excluded.
    The candidate histories' timestamp spans stand in for observation spans.
    Partial histories receive a 0.5 quality factor; confirmed complete histories
    receive 1.0.
    """
    eth_times = _outgoing_times(transactions, "ethereum", eth_wallet)
    tron_times = _outgoing_times(transactions, "tron", tron_wallet)

    evidence: dict[str, int | float | bool] = {
        "ethereum_history_events": len(eth_times),
        "tron_history_events": len(tron_times),
        "ethereum_events": len(eth_times),
        "tron_events": len(tron_times),
        "ethereum_shared_events": 0,
        "tron_shared_events": 0,
        "matches": 0,
        "window_seconds": WINDOW_SECONDS,
        "shared_window_seconds": 0,
        "minimum_shared_window_seconds": MIN_SHARED_WINDOW_SECONDS,
        "minimum_events_per_wallet": MIN_EVENTS_PER_WALLET,
        "quality_factor": 1.0 if history_complete is True else 0.5,
        "history_complete": history_complete is True,
    }
    if not eth_times or not tron_times:
        return 0.0, evidence

    # With no supplied observation bounds, infer the observed range from each
    # candidate's timestamp history and use their intersection as the shared span.
    shared_start = max(eth_times[0], tron_times[0])
    shared_end = min(eth_times[-1], tron_times[-1])
    shared_seconds = max(0.0, (shared_end - shared_start).total_seconds())
    eth_window = [time for time in eth_times if shared_start <= time <= shared_end]
    tron_window = [time for time in tron_times if shared_start <= time <= shared_end]
    evidence["ethereum_shared_events"] = len(eth_window)
    evidence["tron_shared_events"] = len(tron_window)
    evidence["shared_window_seconds"] = shared_seconds
    if (
        shared_seconds < MIN_SHARED_WINDOW_SECONDS
        or len(eth_window) < MIN_EVENTS_PER_WALLET
        or len(tron_window) < MIN_EVENTS_PER_WALLET
    ):
        return 0.0, evidence

    matches = 0
    eth_index = tron_index = 0

    while eth_index < len(eth_window) and tron_index < len(tron_window):
        delta_seconds = (
            eth_window[eth_index] - tron_window[tron_index]
        ).total_seconds()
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

    total_events = len(eth_window) + len(tron_window)
    dice_score = 2.0 * matches / total_events
    evidence["matches"] = matches
    score = dice_score * float(evidence["quality_factor"])
    return float(score), evidence
