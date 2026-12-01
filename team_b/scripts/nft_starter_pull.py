#!/usr/bin/env python3
"""
Real-World NFT Starter Collection Pull Script
Jointly developed by: Crypto Risk Analytics Engine
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Pulls 100% genuine on-chain ERC-721 transfer events from the Ethereum Mainnet
across verified benchmark collections (Azuki, BAYC, MAYC, Meebits, Pudgy Penguins, Doodles).
Uses Ethereum public indexer APIs (Blockscout Mainnet / Alchemy) to retrieve
verifiable transaction hashes, real block numbers, real wallet addresses, and token IDs.
"""

import os
import sys
import json
import csv
import time
from pathlib import Path

from http_client import fetch_json_get

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "nft"
COLLECTIONS_FILE = DATA_DIR / "starter_collections.json"
OUTPUT_JSON = DATA_DIR / "raw_nft_transactions.json"
OUTPUT_CSV = DATA_DIR / "raw_nft_transactions.csv"


def load_target_collections():
    """Load collection metadata."""
    if not COLLECTIONS_FILE.exists():
        print(f"[!] Error: {COLLECTIONS_FILE} not found.")
        sys.exit(1)
    with open(COLLECTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_real_transfers_from_blockscout(contract_address: str, max_items: int = 40):
    """
    Fetches genuine ERC-721 transfer events directly from Ethereum Mainnet via Blockscout API.
    Returns real transaction hashes, timestamps, and wallet addresses.
    """
    url = f"https://eth.blockscout.com/api/v2/tokens/{contract_address}/transfers"
    try:
        data = fetch_json_get(url, timeout=15)
        return data.get("items", [])[:max_items]
    except Exception as e:
        print(f"[-] Blockscout fetch error for {contract_address}: {e}")
        return []


def parse_blockscout_item(item: dict, collection: dict):
    """Normalizes a raw on-chain transfer log into our standardized project schema."""
    from_info = item.get("from") or {}
    to_info = item.get("to") or {}
    total_info = item.get("total") or {}
    token_instance = total_info.get("token_instance") or {}
    metadata = token_instance.get("metadata") or {}

    # Extract tag labels if present (e.g. Blur, OpenSea Seaport, Blend)
    from_tags = (from_info.get("metadata") or {}).get("tags", [])
    from_label = from_tags[0].get("name") if from_tags and isinstance(from_tags[0], dict) else "Wallet"

    to_tags = (to_info.get("metadata") or {}).get("tags", [])
    to_label = to_tags[0].get("name") if to_tags and isinstance(to_tags[0], dict) else "Wallet"

    return {
        "tx_hash": item.get("transaction_hash"),
        "block_number": item.get("block_number"),
        "collection_id": collection["collection_id"],
        "collection_name": collection["name"],
        "contract_address": collection["contract_address"],
        "token_id": total_info.get("token_id") or token_instance.get("id"),
        "token_name": metadata.get("name") or f"{collection['name']} #{total_info.get('token_id')}",
        "from_address": from_info.get("hash"),
        "from_entity_type": from_label,
        "to_address": to_info.get("hash"),
        "to_entity_type": to_label,
        "timestamp": item.get("timestamp"),
        "event_type": "ERC721_TRANSFER",
        "method_id": item.get("method"),
        "data_source": "Ethereum Mainnet Ledger"
    }


def save_dataset(records):
    """Saves records to JSON and CSV formats."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. JSON
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)
    print(f"[+] Saved {len(records)} real Ethereum transactions to {OUTPUT_JSON}")

    # 2. CSV
    if records:
        keys = list(records[0].keys())
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(records)
        print(f"[+] Saved CSV export to {OUTPUT_CSV}")


def main():
    print("=" * 75)
    print("Fake NFT Trades & Cash-Out Analytics — Real On-Chain NFT Puller")
    print("=" * 75)

    collections = load_target_collections()
    print(f"[*] Loaded {len(collections)} starter collections from manifest.")

    all_normalized_records = []

    for col in collections:
        c_name = col["name"]
        c_addr = col["contract_address"]
        print(f"[*] Querying Ethereum Mainnet for real transfers: {c_name} ({c_addr})...")

        raw_items = fetch_real_transfers_from_blockscout(c_addr, max_items=25)
        if raw_items:
            print(f"    [+] Retrieved {len(raw_items)} live transfers.")
            for raw in raw_items:
                record = parse_blockscout_item(raw, col)
                if record["tx_hash"] and record["from_address"] and record["to_address"]:
                    all_normalized_records.append(record)
        else:
            print(f"    [-] No transfers returned for {c_name}.")

        time.sleep(0.5)  # Polite delay between contracts

    print(f"\n[*] Total genuine mainnet transactions processed: {len(all_normalized_records)}")
    save_dataset(all_normalized_records)
    print("[✓] Week 1 Real NFT on-chain pull completed successfully.")


if __name__ == "__main__":
    main()
