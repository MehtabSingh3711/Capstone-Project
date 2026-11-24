"""Combine bridge, timing, and exchange signals into a pair decision."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import pandas as pd

from src.crosschain.exchange import exchange_score
from src.crosschain.funding import funding_score
from src.crosschain.timing import timing_score


FUNDING_WEIGHT = 0.60
TIMING_WEIGHT = 0.25
EXCHANGE_WEIGHT = 0.15
ACCEPTANCE_THRESHOLD = 0.60


def _bounded_score(value: Any) -> float:
    """Convert a component result to a finite score in [0, 1]."""
    try:
        score = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(score):
        return 0.0
    return min(1.0, max(0.0, score))


def link_pair(
    transactions: pd.DataFrame,
    eth_wallet: str,
    tron_wallet: str,
    bridge_links: pd.DataFrame,
    protocols: Mapping[str, Any],
    *,
    scoped_funding_links: pd.DataFrame | None = None,
    history_complete: bool = False,
) -> tuple[float, dict[str, Any]]:
    """Score and decide whether an Ethereum/TRON wallet pair should link.

    The composite is the fixed weighted sum ``0.60*F + 0.25*T + 0.15*E``.
    Funding is a required positive signal backed by the funding scorer's
    explicit availability flag; acceptance also requires two positive signals
    and a composite of at least 0.60.
    """
    funding_raw, funding_evidence = funding_score(
        transactions,
        eth_wallet,
        tron_wallet,
        bridge_links,
        protocols,
        scoped_funding_links=scoped_funding_links,
    )
    timing_raw, timing_evidence = timing_score(
        transactions,
        eth_wallet,
        tron_wallet,
        history_complete=history_complete,
    )
    exchange_raw, exchange_evidence = exchange_score(
        transactions, eth_wallet, tron_wallet, protocols
    )

    funding = _bounded_score(funding_raw)
    timing = _bounded_score(timing_raw)
    exchange = _bounded_score(exchange_raw)
    funding_available = (
        isinstance(funding_evidence, Mapping)
        and funding_evidence.get("funding_available") is True
    )
    positive_signals = sum(value > 0.0 for value in (funding, timing, exchange))
    composite = (
        FUNDING_WEIGHT * funding
        + TIMING_WEIGHT * timing
        + EXCHANGE_WEIGHT * exchange
    )
    accepted = (
        funding > 0.0
        and funding_available
        and positive_signals >= 2
        and composite >= ACCEPTANCE_THRESHOLD
    )
    evidence: dict[str, Any] = {
        "funding_score": funding,
        "timing_score": timing,
        "exchange_score": exchange,
        "funding_available": funding_available,
        "positive_signal_count": positive_signals,
        "funding_evidence": dict(funding_evidence)
        if isinstance(funding_evidence, Mapping)
        else {},
        "timing_evidence": dict(timing_evidence)
        if isinstance(timing_evidence, Mapping)
        else {},
        "exchange_evidence": dict(exchange_evidence)
        if isinstance(exchange_evidence, Mapping)
        else {},
        "weights": {
            "funding": FUNDING_WEIGHT,
            "timing": TIMING_WEIGHT,
            "exchange": EXCHANGE_WEIGHT,
        },
        "acceptance_threshold": ACCEPTANCE_THRESHOLD,
        "accepted": accepted,
    }
    return composite, evidence
