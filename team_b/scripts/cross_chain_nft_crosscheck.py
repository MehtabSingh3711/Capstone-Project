#!/usr/bin/env python3
"""
Cross-Chain & NFT Risk Overlap Evaluator
Capstone: Cross-Chain Crypto Risk Analytics Platform

Ingests external cross-chain bridge cluster exports (Ethereum <-> TRON) if available
from the cross-chain linker module, and checks whether any wallets flagged for NFT wash
trading also appear in bridge deposit/withdrawal clusters.

If no upstream cross-chain dataset has been exported yet, logs an unverified/awaiting
status rather than fabricating synthetic bridge clusters.
"""

import sys
import json
import csv
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

NFT_WASH_JSON = DATA_DIR / "nft" / "wash_trade_results.json"
CROSS_CHAIN_CLUSTERS_FILE = DATA_DIR / "cross_chain_clusters.json"
OUTPUT_JSON = DATA_DIR / "cross_chain_crosscheck.json"
OUTPUT_CSV = DATA_DIR / "cross_chain_crosscheck.csv"


def load_cross_chain_clusters() -> list[dict]:
    """Loads external cross-chain clusters if exported by the cross-chain module."""
    if CROSS_CHAIN_CLUSTERS_FILE.exists():
        try:
            with open(CROSS_CHAIN_CLUSTERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
                elif isinstance(data, dict):
                    return data.get("clusters", data.get("pairs", []))
        except Exception as e:
            print(f"[!] Warning reading {CROSS_CHAIN_CLUSTERS_FILE}: {e}")
    return []


def perform_cross_check() -> dict:
    """Intersects upstream cross-chain clusters with NFT wash-trading flags."""
    print("[+] Evaluating Cross-Chain Bridge & NFT Wash Trade Overlaps...")

    if not NFT_WASH_JSON.exists():
        raise FileNotFoundError(f"Missing {NFT_WASH_JSON}")

    with open(NFT_WASH_JSON, "r", encoding="utf-8") as f:
        wash_data = json.load(f)

    flagged_wallets = wash_data.get("wallet_risk_scores", {})
    wash_flags = wash_data.get("flags", [])
    cross_chain_clusters = load_cross_chain_clusters()

    # Index wash flags by wallet
    wallet_patterns = {}
    for flag in wash_flags:
        p_type = flag.get("pattern_type", "UNKNOWN")
        c_name = flag.get("collection_name", "NFT")
        for w in flag.get("involved_wallets", []):
            w_lower = str(w).lower()
            if w_lower not in wallet_patterns:
                wallet_patterns[w_lower] = []
            wallet_patterns[w_lower].append(f"{p_type} ({c_name})")

    overlaps = []
    if cross_chain_clusters:
        for cluster in cross_chain_clusters:
            eth_addr = str(cluster.get("eth_wallet", "")).lower()
            if eth_addr and eth_addr in flagged_wallets:
                w_info = flagged_wallets[eth_addr]
                patterns = list(set(wallet_patterns.get(eth_addr, ["WASH_TRADE_PARTICIPANT"])))
                
                b_score = float(w_info.get("risk_score", 50.0))
                a_score = float(cluster.get("confidence_score", cluster.get("risk_score", 50.0)))
                combined_score = round((b_score * a_score) ** 0.5, 2)

                overlap_record = {
                    "overlap_id": f"XC-OVL-{len(overlaps)+1:03d}",
                    "ethereum_wallet": eth_addr,
                    "tron_wallet": cluster.get("tron_wallet", "UNKNOWN"),
                    "bridge_protocol": cluster.get("bridge_protocol", "Cross-Chain Bridge"),
                    "bridge_volume_usdt": cluster.get("bridge_volume_usdt", 0.0),
                    "bridge_timestamp": cluster.get("bridge_timestamp", ""),
                    "cross_chain_cluster_id": cluster.get("cluster_id", "XC-000"),
                    "cross_chain_confidence": a_score,
                    "nft_risk_score": b_score,
                    "risk_tier": w_info.get("risk_tier", "MEDIUM"),
                    "detected_nft_patterns": patterns,
                    "combined_overlap_score": combined_score,
                    "investigation_priority": "ELEVATED" if combined_score >= 70.0 else "STANDARD",
                    "forensic_synthesis": (
                        f"Candidate multi-chain activity: Wallet {eth_addr[:10]}... identified in "
                        f"{', '.join(patterns[:2])} on Ethereum with linked cross-chain movement."
                    )
                }
                overlaps.append(overlap_record)

        overlaps.sort(key=lambda x: x["combined_overlap_score"], reverse=True)

    status_msg = (
        f"Processed {len(cross_chain_clusters)} upstream cross-chain clusters. "
        f"Found {len(overlaps)} candidate multi-chain overlaps."
        if cross_chain_clusters
        else "Upstream cross-chain bridge cluster feed not detected. Cross-check module is initialized and ready for ingest."
    )

    summary = {
        "metadata": {
            "evaluation_module": "Cross-Chain & NFT Fraud Correlation",
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "upstream_clusters_available": len(cross_chain_clusters) > 0,
            "upstream_clusters_count": len(cross_chain_clusters),
            "flagged_wallets_screened": len(flagged_wallets),
            "confirmed_overlaps_count": len(overlaps),
            "status": "COMPLETED" if cross_chain_clusters else "AWAITING_UPSTREAM_CROSS_CHAIN_FEED",
        },
        "findings": {
            "overlap_count": len(overlaps),
            "high_priority_overlaps": len([o for o in overlaps if o["investigation_priority"] == "ELEVATED"]),
            "summary_note": status_msg
        },
        "overlapping_actors": overlaps
    }

    # Save JSON & CSV
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    df_out = pd.DataFrame(overlaps if overlaps else [
        {
            "overlap_id": "NONE",
            "ethereum_wallet": "N/A",
            "tron_wallet": "N/A",
            "bridge_protocol": "N/A",
            "bridge_volume_usdt": 0.0,
            "bridge_timestamp": "N/A",
            "cross_chain_cluster_id": "N/A",
            "cross_chain_confidence": 0.0,
            "nft_risk_score": 0.0,
            "risk_tier": "N/A",
            "detected_nft_patterns": "None",
            "combined_overlap_score": 0.0,
            "investigation_priority": "NONE",
            "forensic_synthesis": "No upstream cross-chain clusters linked."
        }
    ])
    df_out.to_csv(OUTPUT_CSV, index=False)

    print(f"[✓] Cross-check evaluation completed: {status_msg}")
    print(f"[✓] Saved JSON summary to {OUTPUT_JSON}")
    print(f"[✓] Saved CSV table to {OUTPUT_CSV}")
    return summary


if __name__ == "__main__":
    perform_cross_check()
