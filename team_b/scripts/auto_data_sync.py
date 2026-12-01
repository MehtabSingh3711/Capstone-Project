#!/usr/bin/env python3
"""
Automated Continuous Live Data Ingestion & Pipeline Sync Engine
Cross-Chain Crypto Risk Analytics Platform

Automatically polls live Ethereum Mainnet blockchain logs and live P2P market listings.
Deduplicates incoming transactions against existing datasets, standardizes address casing,
appends new data to persistent Parquet/CSV storage, and triggers risk analytics.
"""

import os
import sys
import json
import time
import argparse
from pathlib import Path

from http_client import fetch_json_get
from datetime import datetime, timezone

import pandas as pd
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "nft"
P2P_DIR = BASE_DIR / "data" / "p2p_ads"
SCRIPTS_DIR = BASE_DIR / "scripts"

COLLECTIONS_FILE = DATA_DIR / "starter_collections.json"
RAW_PARQUET = DATA_DIR / "raw_nft_transactions.parquet"
RAW_CSV = DATA_DIR / "raw_nft_transactions.csv"
CLEAN_PARQUET = DATA_DIR / "cleaned_nft_transfers.parquet"
CLEAN_CSV = DATA_DIR / "cleaned_nft_transfers.csv"
CLEAN_JSON = DATA_DIR / "cleaned_nft_transfers.json"
SAMPLE_CSV = DATA_DIR / "cleaned_nft_transfers.csv"
PROFILE_JSON = DATA_DIR / "data_profile_summary.json"

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"


def load_collections() -> list[dict]:
    """Loads monitored collection metadata."""
    if not COLLECTIONS_FILE.exists():
        print(f"[!] Error: {COLLECTIONS_FILE} not found.")
        sys.exit(1)
    with open(COLLECTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_live_token_transfers(contract_address: str, limit: int = 50) -> list[dict]:
    """Fetches live ERC-721 transfers directly from Ethereum Mainnet via Blockscout API v2."""
    url = f"https://eth.blockscout.com/api/v2/tokens/{contract_address}/transfers"
    try:
        data = fetch_json_get(url, timeout=12)
        return data.get("items", [])[:limit]
    except Exception as e:
        print(f"[-] Fetch error for {contract_address}: {e}")
        return []


def parse_blockscout_record(item: dict, col: dict) -> dict:
    """Standardizes raw transfer item."""
    from_info = item.get("from") or {}
    to_info = item.get("to") or {}
    total_info = item.get("total") or {}
    token_instance = total_info.get("token_instance") or {}
    metadata = token_instance.get("metadata") or {}

    from_addr = (from_info.get("hash") or "").strip().lower()
    to_addr = (to_info.get("hash") or "").strip().lower()

    from_tags = (from_info.get("metadata") or {}).get("tags", [])
    from_label = from_tags[0].get("name") if from_tags and isinstance(from_tags[0], dict) else "Wallet"

    to_tags = (to_info.get("metadata") or {}).get("tags", [])
    to_label = to_tags[0].get("name") if to_tags and isinstance(to_tags[0], dict) else "Wallet"

    token_id = str(total_info.get("token_id") or token_instance.get("id") or "")

    # Categorize event type
    if from_addr == ZERO_ADDRESS or not from_addr:
        event_type = "MINT"
    elif "Blur" in from_label or "OpenSea" in from_label or "Seaport" in from_label or "Exchange" in from_label:
        event_type = "SALE"
    else:
        event_type = "TRANSFER"

    ts = item.get("timestamp")
    epoch = 0
    if ts:
        try:
            dt = pd.to_datetime(ts, utc=True)
            epoch = int(dt.timestamp())
        except Exception:
            epoch = 0

    return {
        "tx_hash": item.get("transaction_hash"),
        "block_number": item.get("block_number"),
        "collection_id": col["collection_id"],
        "collection_name": col["name"],
        "contract_address": col["contract_address"].lower(),
        "token_id": token_id,
        "token_name": metadata.get("name") or f"{col['name']} #{token_id}",
        "from_address": from_addr,
        "from_entity_type": from_label,
        "to_address": to_addr,
        "to_entity_type": to_label,
        "timestamp": ts,
        "timestamp_epoch": epoch,
        "timestamp_iso": ts,
        "event_type": event_type,
        "method_id": (item.get("method") or "").lower(),
        "marketplace": from_label if "Wallet" not in from_label else "Direct Transfer",
        "value_eth": None,
        "has_recorded_price": False,
        "is_zero_cost_transfer": True,
        "is_mint": (from_addr == ZERO_ADDRESS),
        "data_source": "Ethereum Mainnet via Blockscout v2 API"
    }


def sync_onchain_data() -> int:
    """
    Polls live Ethereum Mainnet, deduplicates against existing records,
    and appends new records to Parquet & CSV.
    """
    print("\n" + "=" * 80)
    print("SYNCING LIVE ON-CHAIN BLOCKCHAIN DATA")
    print("=" * 80)

    collections = load_collections()
    existing_df = None
    if CLEAN_PARQUET.exists():
        existing_df = pd.read_parquet(CLEAN_PARQUET, engine="pyarrow")
    elif CLEAN_CSV.exists():
        existing_df = pd.read_csv(CLEAN_CSV)

    existing_keys = set()
    if existing_df is not None and not existing_df.empty:
        for _, row in existing_df.iterrows():
            key = (str(row.get("tx_hash")), str(row.get("token_id")), str(row.get("from_address")).lower(), str(row.get("to_address")).lower())
            existing_keys.add(key)

    new_records = []
    total_fetched = 0

    for col in collections:
        items = fetch_live_token_transfers(col["contract_address"], limit=50)
        total_fetched += len(items)
        for item in items:
            parsed = parse_blockscout_record(item, col)
            key = (str(parsed["tx_hash"]), str(parsed["token_id"]), str(parsed["from_address"]).lower(), str(parsed["to_address"]).lower())
            if key not in existing_keys:
                new_records.append(parsed)
                existing_keys.add(key)

    print(f"[*] Fetched {total_fetched} live transactions from Ethereum Mainnet across {len(collections)} collections.")
    print(f"[+] Identified {len(new_records)} NEW transactions not previously recorded.")

    if len(new_records) > 0:
        new_df = pd.DataFrame(new_records)
        if existing_df is not None and not existing_df.empty:
            combined_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            combined_df = new_df

        # Sort by block_number / timestamp
        sort_cols = [c for c in ["block_number", "timestamp_epoch"] if c in combined_df.columns]
        if sort_cols:
            combined_df = combined_df.sort_values(by=sort_cols, ascending=True).reset_index(drop=True)

        # Save all formats
        combined_df.to_parquet(CLEAN_PARQUET, index=False, engine="pyarrow")
        combined_df.to_parquet(RAW_PARQUET, index=False, engine="pyarrow")
        combined_df.to_csv(CLEAN_CSV, index=False, encoding="utf-8")
        combined_df.to_csv(RAW_CSV, index=False, encoding="utf-8")
        combined_df.to_csv(SAMPLE_CSV, index=False, encoding="utf-8")

        records_json = combined_df.to_dict(orient="records")
        with open(CLEAN_JSON, "w", encoding="utf-8") as f:
            json.dump(records_json, f, indent=2)

        print(f"[✓] Successfully appended {len(new_records)} new transactions. Database updated: {len(combined_df)} total transactions.")
    else:
        print("[✓] All live records are already synced. Database is up to date.")

    return len(new_records)


def sync_p2p_data():
    """Polls live real P2P orderbook market listings."""
    print("\n" + "=" * 80)
    print("SYNCING LIVE P2P MARKET LISTINGS")
    print("=" * 80)
    collector_script = SCRIPTS_DIR / "p2p_ad_collector.py"
    if collector_script.exists():
        import subprocess
        subprocess.run([sys.executable, str(collector_script), "--pages", "3"], check=False)


def trigger_pipeline():
    """Executes master analytics pipeline to recalculate risk scores."""
    print("\n" + "=" * 80)
    print("TRIGGERING RISK ANALYTICS PIPELINE")
    print("=" * 80)
    pipeline_script = SCRIPTS_DIR / "run_full_pipeline.py"
    if pipeline_script.exists():
        import subprocess
        subprocess.run([sys.executable, str(pipeline_script)], check=False)


def main():
    parser = argparse.ArgumentParser(description="Automated Continuous Live Data Ingestion & Pipeline Sync Engine")
    parser.add_argument("--daemon", action="store_true", help="Run continuously as background daemon")
    parser.add_argument("--interval", type=int, default=60, help="Daemon polling interval in seconds (default: 60s)")
    parser.add_argument("--once", action="store_true", help="Run single sync pass and exit")
    args = parser.parse_args()

    if args.daemon:
        print("=" * 80)
        print(f"AUTOMATED LIVE DATA SYNC DAEMON ACTIVE (Polling every {args.interval}s)")
        print("=" * 80)
        while True:
            try:
                new_tx_count = sync_onchain_data()
                sync_p2p_data()
                trigger_pipeline()
                print(f"\n[*] Sleep for {args.interval} seconds... (Press Ctrl+C to stop)")
                time.sleep(args.interval)
            except KeyboardInterrupt:
                print("\n[!] Daemon stopped by user.")
                break
            except Exception as e:
                print(f"[!] Daemon error: {e}")
                time.sleep(args.interval)
    else:
        print("=" * 80)
        print("AUTOMATED LIVE DATA INGESTION & PIPELINE SYNC PASS")
        print("=" * 80)
        sync_onchain_data()
        sync_p2p_data()
        trigger_pipeline()
        print("\n[✓] Data sync and pipeline execution completed.")


if __name__ == "__main__":
    main()
