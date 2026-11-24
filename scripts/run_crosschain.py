"""Generate cross-chain matches from cached history and verified evidence."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import EXPORTS_DIR, KNOWN_BAD_DATA_DIR
from src.crosschain.linker import link_pair


EXPORT_COLUMNS = ["wallet_a", "chain_a", "wallet_b", "chain_b", "confidence", "evidence"]
STRING_COLUMNS = ["wallet_a", "chain_a", "wallet_b", "chain_b", "evidence"]
BRIDGE_COLUMNS = [
    "chain", "tx_hash", "wallet", "counterpart_chain", "counterpart_wallet",
    "protocol", "source_url", "verified",
]
SCOPED_COLUMNS = [
    "scope_id", "funder_id", "chain", "tx_hash", "funder", "recipient",
    "source_url", "verified",
]


def _wallet(value: Any, chain: str) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if not text:
        return None
    return text.lower() if chain == "ethereum" else text


def _verified(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or pd.isna(value):
        return False
    return str(value).strip().casefold() in {"true", "1", "yes", "y"}


def _distinct_wallets(flagged: pd.DataFrame) -> dict[str, set[str]]:
    result = {"ethereum": set(), "tron": set()}
    if not isinstance(flagged, pd.DataFrame) or not {"wallet", "chain"}.issubset(flagged.columns):
        raise ValueError("flagged wallets must contain wallet and chain columns")
    for wallet, chain_value in flagged[["wallet", "chain"]].itertuples(index=False, name=None):
        if chain_value is None or pd.isna(chain_value):
            continue
        chain = str(chain_value).strip().lower()
        if chain in result:
            normalized = _wallet(wallet, chain)
            if normalized:
                result[chain].add(normalized)
    return result


def _bridge_candidates(
    bridge_links: pd.DataFrame, wallets: dict[str, set[str]]
) -> set[tuple[str, str]]:
    if not isinstance(bridge_links, pd.DataFrame) or not set(BRIDGE_COLUMNS).issubset(bridge_links.columns):
        return set()
    candidates: set[tuple[str, str]] = set()
    for row in bridge_links.itertuples(index=False):
        values = row._asdict()
        if not _verified(values.get("verified")):
            continue
        chain = str(values.get("chain", "")).strip().lower()
        other_chain = str(values.get("counterpart_chain", "")).strip().lower()
        if {chain, other_chain} != {"ethereum", "tron"}:
            continue
        source = _wallet(values.get("wallet"), chain)
        counterpart = _wallet(values.get("counterpart_wallet"), other_chain)
        eth, tron = (source, counterpart) if chain == "ethereum" else (counterpart, source)
        if eth in wallets["ethereum"] and tron in wallets["tron"]:
            candidates.add((eth, tron))
    return candidates


def _scoped_candidates(
    scoped_links: pd.DataFrame | None, wallets: dict[str, set[str]]
) -> set[tuple[str, str]]:
    if not isinstance(scoped_links, pd.DataFrame) or not set(SCOPED_COLUMNS).issubset(scoped_links.columns):
        return set()
    grouped: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: {"ethereum": set(), "tron": set()}
    )
    for row in scoped_links.itertuples(index=False):
        values = row._asdict()
        if not _verified(values.get("verified")):
            continue
        chain = str(values.get("chain", "")).strip().lower()
        scope = values.get("scope_id")
        funder_id = values.get("funder_id")
        if chain not in wallets or scope is None or funder_id is None or pd.isna(scope) or pd.isna(funder_id):
            continue
        scope_text, funder_text = str(scope).strip(), str(funder_id).strip()
        recipient = _wallet(values.get("recipient"), chain)
        if scope_text and funder_text and recipient in wallets[chain]:
            grouped[(scope_text, funder_text)][chain].add(recipient)
    candidates = set()
    for recipients in grouped.values():
        candidates.update(
            (eth, tron)
            for eth in recipients["ethereum"]
            for tron in recipients["tron"]
        )
    return candidates


def generate_crosschain_matches(
    transactions: pd.DataFrame,
    flagged: pd.DataFrame,
    bridge_links: pd.DataFrame,
    protocols: dict[str, Any],
    scoped_links: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Score only pairs with a bridge or scoped-funding evidence path."""
    wallets = _distinct_wallets(flagged)
    cartesian_pairs = len(wallets["ethereum"]) * len(wallets["tron"])
    candidates = _bridge_candidates(bridge_links, wallets)
    candidates.update(_scoped_candidates(scoped_links, wallets))

    accepted_rows = []
    funding_available_pairs = 0
    for eth_wallet, tron_wallet in sorted(candidates):
        confidence, evidence = link_pair(
            transactions,
            eth_wallet,
            tron_wallet,
            bridge_links,
            protocols,
            scoped_funding_links=scoped_links,
        )
        if evidence.get("funding_available") is True:
            funding_available_pairs += 1
        if evidence.get("accepted") is True:
            accepted_rows.append(
                {
                    "wallet_a": eth_wallet,
                    "chain_a": "ethereum",
                    "wallet_b": tron_wallet,
                    "chain_b": "tron",
                    "confidence": round(float(confidence) * 100.0, 8),
                    "evidence": json.dumps(evidence, sort_keys=True, separators=(",", ":"), default=str),
                }
            )
    matches = pd.DataFrame(accepted_rows, columns=EXPORT_COLUMNS)
    for column in STRING_COLUMNS:
        matches[column] = matches[column].astype("string")
    matches["confidence"] = pd.to_numeric(matches["confidence"], errors="coerce").astype("float64")
    metrics = {
        "ethereum_wallets": len(wallets["ethereum"]),
        "tron_wallets": len(wallets["tron"]),
        "cartesian_pairs": cartesian_pairs,
        "candidate_pairs": len(candidates),
        "scored_pairs": len(candidates),
        "funding_available_pairs": funding_available_pairs,
        "accepted_matches": len(matches),
    }
    return matches, metrics


def build_clusters(matches: pd.DataFrame) -> list[dict[str, Any]]:
    clusters = []
    ordered = matches.sort_values(["wallet_a", "wallet_b"], kind="mergesort")
    for index, row in enumerate(ordered.itertuples(index=False), start=1):
        evidence = json.loads(row.evidence) if isinstance(row.evidence, str) else {}
        funding = evidence.get("funding_evidence", {})
        cluster = {
            "cluster_id": f"crosschain-{index:06d}",
            "eth_wallet": str(row.wallet_a),
            "tron_wallet": str(row.wallet_b),
            "confidence_score": float(row.confidence),
        }
        if funding.get("verified_bridge") is True:
            if funding.get("protocol"):
                cluster["bridge_protocol"] = funding["protocol"]
            if funding.get("tx_hash"):
                cluster["tx_hash"] = funding["tx_hash"]
            if funding.get("source_url"):
                cluster["source_url"] = funding["source_url"]
        elif funding.get("funding_evidence_type") == "scoped_common_funder":
            cluster["evidence_type"] = "scoped_common_funder"
            cluster["scope_id"] = funding.get("scope_id")
            cluster["funder_id"] = funding.get("funder_id")
        clusters.append(cluster)
    return clusters


def export_crosschain_matches(
    matches: pd.DataFrame, export_dir: Path = EXPORTS_DIR
) -> tuple[Path, Path, Path]:
    export_dir.mkdir(parents=True, exist_ok=True)
    csv_path = export_dir / "crosschain_matches.csv"
    parquet_path = export_dir / "crosschain_matches.parquet"
    json_path = export_dir / "cross_chain_clusters.json"
    normalized = matches.reindex(columns=EXPORT_COLUMNS).copy()
    for column in STRING_COLUMNS:
        normalized[column] = normalized[column].astype("string")
    normalized["confidence"] = pd.to_numeric(normalized["confidence"], errors="coerce").astype("float64")
    normalized.to_csv(csv_path, index=False)
    normalized.to_parquet(parquet_path, index=False)
    json_path.write_text(json.dumps(build_clusters(normalized), indent=2) + "\n", encoding="utf-8")
    return csv_path, parquet_path, json_path


def main() -> None:
    # Import at runtime so pure export helpers remain usable without ingestion
    # dependencies; the CLI still reuses the shared normalized-cache loader.
    from src.model.apply import load_transactions

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exports-dir", type=Path, default=EXPORTS_DIR)
    parser.add_argument("--known-bad-dir", type=Path, default=KNOWN_BAD_DATA_DIR)
    args = parser.parse_args()

    flagged = pd.read_csv(args.exports_dir / "flagged_wallets.csv", usecols=["wallet", "chain"], dtype="string")
    bridge_links = pd.read_csv(args.known_bad_dir / "bridge_links.csv", dtype="string")
    protocols = json.loads((args.known_bad_dir / "protocols.json").read_text(encoding="utf-8"))
    scoped_path = args.known_bad_dir / "scoped_funding_links.csv"
    scoped_links = pd.read_csv(scoped_path, dtype="string") if scoped_path.exists() else None
    transactions = load_transactions()
    matches, metrics = generate_crosschain_matches(
        transactions, flagged, bridge_links, protocols, scoped_links
    )
    export_crosschain_matches(matches, args.exports_dir)
    print(json.dumps(metrics, sort_keys=True))


if __name__ == "__main__":
    main()
