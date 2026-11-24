"""Generate and run an isolated synthetic cross-chain linker demonstration."""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.crosschain.linker import link_pair  # noqa: E402
from src.schema import TRANSACTION_COLUMNS  # noqa: E402


DEMO_DIR = ROOT / "data" / "demo"
OUTPUT_FILES = {
    "bridge": "synthetic_bridge_links.csv",
    "transactions": "synthetic_transactions.csv",
    "pairs": "synthetic_pairs.csv",
    "matches": "demo_matches.csv",
    "clusters": "demo_clusters.json",
}
PROTOCOLS = {
    "0xdemoprotocol": "Popular Exchange", "TDEMOprotocol": "Popular Exchange",
    "0xdemolocal": "Local Exchange", "TDEMOlocal": "Local Exchange",
}


def _fixtures() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    bridge_rows: list[dict[str, object]] = []
    transaction_rows: list[dict[str, object]] = []
    pair_rows: list[dict[str, object]] = []

    def tx(chain: str, tx_hash: str, ts: str, sender: str, recipient: str) -> None:
        transaction_rows.append({
            "chain": chain, "tx_hash": tx_hash, "ts_utc": ts, "from_addr": sender,
            "to_addr": recipient, "asset": "DEMO", "amount": Decimal("1.0"),
            "token_contract": None, "kind": "native", "nft_token_id": None,
            "block": 1,
        })

    for index in range(20):
        eth = f"0xdemoeth{index:03d}"
        tron = f"TDEMOwallet{index:03d}"
        case_id = f"DEMO-{index + 1:02d}"
        category = "verified_bridge_and_timing" if index < 10 else (
            "timing_only_decoy" if index < 15 else "popular_exchange_decoy"
        )
        pair_rows.append({
            "case_id": case_id, "wallet_a": eth, "chain_a": "ethereum",
            "wallet_b": tron, "chain_b": "tron", "expected_match": index < 10,
            "scenario": category, "synthetic": True,
        })
        if index < 10:
            tx("ethereum", f"DEMObridgeE{index}", "2025-01-01T00:00:00Z", eth, "0xdemobridge")
            bridge_rows.append({
                "chain": "ethereum", "tx_hash": f"DEMObridgeE{index}", "wallet": eth,
                "counterpart_chain": "tron", "counterpart_wallet": tron,
                "protocol": "Demo Bridge", "source_url": "https://example.invalid/demo-bridge",
                "verified": True, "synthetic": True,
            })
        if index < 15:
            for chain, wallet, prefix in (("ethereum", eth, "E"), ("tron", tron, "T")):
                for day in range(3):
                    other = f"0xdemoother{index}{day}" if chain == "ethereum" else f"TDEMOother{index}{day}"
                    tx(chain, f"DEMO{prefix}{index}-{day}", f"2025-01-0{day + 1}T12:00:00Z", wallet, other)
        if index >= 15:
            tx("ethereum", f"DEMOexchangeE{index}", "2025-01-01T00:00:00Z", eth, "0xdemoprotocol")
            tx("tron", f"DEMOexchangeT{index}", "2025-01-01T00:00:00Z", tron, "TDEMOprotocol")
    for index in range(5):
        wallet = f"0xdemo_reference{index}"
        tx("ethereum", f"DEMOreferenceE{index}", "2025-01-01T00:00:00Z", wallet, "0xdemoprotocol")
        tx("ethereum", f"DEMOreferenceL{index}", "2025-01-01T00:00:00Z", wallet, "0xdemolocal")
        local_wallet = f"0xdemo_localref{index}"
        tx("ethereum", f"DEMOLocalReference{index}", "2025-01-01T00:00:00Z", local_wallet, "0xdemolocal")

    bridge = pd.DataFrame(bridge_rows, columns=[
        "chain", "tx_hash", "wallet", "counterpart_chain", "counterpart_wallet",
        "protocol", "source_url", "verified", "synthetic",
    ])
    transactions = pd.DataFrame(transaction_rows, columns=TRANSACTION_COLUMNS)
    transactions["ts_utc"] = pd.to_datetime(transactions["ts_utc"], utc=True)
    pairs = pd.DataFrame(pair_rows)
    return bridge, transactions, pairs


def run_demo(output_dir: Path = DEMO_DIR) -> tuple[pd.DataFrame, list[dict[str, object]]]:
    """Regenerate synthetic inputs and outputs beneath data/demo only."""
    output_dir = output_dir.resolve()
    if not output_dir.is_relative_to(DEMO_DIR.resolve()):
        raise ValueError("Demo output must remain under data/demo")
    output_dir.mkdir(parents=True, exist_ok=True)
    bridge, transactions, pairs = _fixtures()
    bridge.to_csv(output_dir / OUTPUT_FILES["bridge"], index=False)
    transactions.to_csv(output_dir / OUTPUT_FILES["transactions"], index=False)
    pairs.to_csv(output_dir / OUTPUT_FILES["pairs"], index=False)

    results: list[dict[str, object]] = []
    clusters: list[dict[str, object]] = []
    for pair in pairs.itertuples(index=False):
        score, evidence = link_pair(
            transactions, pair.wallet_a, pair.wallet_b, bridge, PROTOCOLS,
            history_complete=True,
        )
        actual = bool(evidence["accepted"])
        results.append({
            "case_id": pair.case_id, "wallet_a": pair.wallet_a, "chain_a": pair.chain_a,
            "wallet_b": pair.wallet_b, "chain_b": pair.chain_b,
            "expected_match": bool(pair.expected_match), "actual_match": actual,
            "confidence": round(score * 100, 2), "scenario": pair.scenario,
            "evidence": json.dumps(evidence, sort_keys=True), "synthetic": True,
        })
        if actual:
            clusters.append({
                "cluster_id": pair.case_id, "eth_wallet": pair.wallet_a,
                "tron_wallet": pair.wallet_b, "confidence_score": round(score * 100, 2),
                "bridge_protocol": "Demo Bridge", "synthetic": True,
            })
    result_frame = pd.DataFrame(results)
    result_frame.loc[result_frame["actual_match"]].to_csv(
        output_dir / OUTPUT_FILES["matches"], index=False
    )
    (output_dir / OUTPUT_FILES["clusters"]).write_text(
        json.dumps({"synthetic": True, "clusters": clusters}, indent=2) + "\n",
        encoding="utf-8",
    )
    return result_frame, clusters


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    results, clusters = run_demo()
    print(f"Synthetic cases: {len(results)}; accepted: {len(clusters)}; output: {DEMO_DIR}")


if __name__ == "__main__":
    main()
