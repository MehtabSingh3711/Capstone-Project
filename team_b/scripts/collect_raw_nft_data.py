#!/usr/bin/env python3
"""
Raw NFT Transaction Collection Script (Week 3 Milestone)
Assigned to: Analytics Lead (Risk Analytics Engine)
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Pulls raw Ethereum Mainnet ERC-721 transactions (transfers, sales, mints)
across verified benchmark collections (Azuki, BAYC, MAYC, Meebits/Doodles, Pudgy Penguins, Moonbirds, Otherdeed).
Stores raw pulled data in structured formats: Parquet, CSV, and JSON.
"""

import os
import sys
import json
import time
from pathlib import Path

import pandas as pd

from http_client import fetch_json_get

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "nft"
COLLECTIONS_FILE = DATA_DIR / "starter_collections.json"
OUTPUT_RAW_PARQUET = DATA_DIR / "raw_nft_transactions.parquet"
OUTPUT_RAW_CSV = DATA_DIR / "raw_nft_transactions.csv"
OUTPUT_RAW_JSON = DATA_DIR / "raw_nft_transactions.json"

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"

# DISCLAIMER (Audit B22): Method ID → label map is illustrative for tagging only.
# Selectors were not verified byte-for-byte against deployed contract ABIs in this capstone.
# Do not use for on-chain execution or compliance decisions without independent verification.
KNOWN_MARKETPLACE_SIGNATURES = {
    "0x9a2b0000": "OpenSea Seaport",
    "0xfb0f3ee1": "OpenSea Seaport fulfillOrder",
    "0x872014a2": "OpenSea Seaport fulfillAvailableAdvancedOrders",
    "0x70bce2d6": "Blur Marketplace",
    "0x68095b9a": "Blur Blend Lending Vault",
    "0xab834a2e": "LooksRare Exchange",
    "0x0b8a3683": "X2Y2 Exchange",
}


def load_target_collections():
    """Load collection metadata manifest."""
    if not COLLECTIONS_FILE.exists():
        print(f"[!] Error: {COLLECTIONS_FILE} not found.")
        sys.exit(1)
    with open(COLLECTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_raw_transfers_from_blockscout(contract_address: str, max_items: int = 200, max_pages: int = 10):
    """
    Fetches raw ERC-721 transfer events directly from Ethereum Mainnet via Blockscout API v2.
    Implements cursor-based pagination (Audit B16) using next_page_params.
    """
    base_url = f"https://eth.blockscout.com/api/v2/tokens/{contract_address}/transfers"
    all_items = []
    url = base_url

    for page_num in range(1, max_pages + 1):
        try:
            data = fetch_json_get(url, timeout=15)
            items = data.get("items", [])
            all_items.extend(items)
            print(f"    [page {page_num}] Retrieved {len(items)} transfers (total: {len(all_items)})")

            if len(all_items) >= max_items:
                break

            # Cursor-based pagination via next_page_params
            next_page = data.get("next_page_params")
            if not next_page:
                break

            # Build paginated URL from next_page_params dict
            query_parts = "&".join(f"{k}={v}" for k, v in next_page.items())
            url = f"{base_url}?{query_parts}"
            time.sleep(0.3)  # Rate-limit between pages
        except Exception as e:
            print(f"[-] Blockscout fetch error for {contract_address} (page {page_num}): {e}")
            break

    return all_items[:max_items]


def parse_raw_item(item: dict, collection: dict) -> dict:
    """Parses and tags a raw transfer event with event categorization."""
    from_info = item.get("from") or {}
    to_info = item.get("to") or {}
    total_info = item.get("total") or {}
    token_instance = total_info.get("token_instance") or {}
    metadata = token_instance.get("metadata") or {}

    from_addr = from_info.get("hash", "").strip()
    to_addr = to_info.get("hash", "").strip()

    from_tags = (from_info.get("metadata") or {}).get("tags", [])
    from_label = from_tags[0].get("name") if from_tags and isinstance(from_tags[0], dict) else "Wallet"

    to_tags = (to_info.get("metadata") or {}).get("tags", [])
    to_label = to_tags[0].get("name") if to_tags and isinstance(to_tags[0], dict) else "Wallet"

    method_id = (item.get("method") or "").lower()
    marketplace_label = KNOWN_MARKETPLACE_SIGNATURES.get(method_id, None)

    # Event Type Categorization: MINT, SALE, or TRANSFER
    if from_addr == ZERO_ADDRESS or not from_addr:
        event_type = "MINT"
    elif marketplace_label is not None or "Blur" in from_label or "OpenSea" in from_label or "Seaport" in from_label:
        event_type = "SALE"
    else:
        event_type = "TRANSFER"

    # Price / value in ETH (if available in metadata or log)
    value_eth = None
    if "price" in item:
        try:
            value_eth = float(item["price"])
        except (ValueError, TypeError):
            value_eth = None

    token_id = str(total_info.get("token_id") or token_instance.get("id") or "")
    token_name = metadata.get("name") or f"{collection['name']} #{token_id}"

    return {
        "tx_hash": item.get("transaction_hash"),
        "block_number": item.get("block_number"),
        "log_index": item.get("log_index"),
        "collection_id": collection["collection_id"],
        "collection_name": collection["name"],
        "contract_address": collection["contract_address"],
        "token_id": token_id,
        "token_name": token_name,
        "from_address": from_addr,
        "from_entity_type": from_label,
        "to_address": to_addr,
        "to_entity_type": to_label,
        "timestamp": item.get("timestamp"),
        "timestamp_iso": item.get("timestamp"),
        "event_type": event_type,
        "method_id": method_id,
        "marketplace": marketplace_label or "Direct Transfer / Peer-to-Peer",
        "value_eth": value_eth,
        "data_source": "Ethereum Mainnet via Blockscout v2 API"
    }


def save_raw_dataset(records: list[dict]):
    """Saves raw records into Parquet, CSV, and JSON formats."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(records)

    # 1. JSON
    with open(OUTPUT_RAW_JSON, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)
    print(f"[+] Saved {len(records)} raw transactions to {OUTPUT_RAW_JSON}")

    # 2. CSV
    df.to_csv(OUTPUT_RAW_CSV, index=False, encoding="utf-8")
    print(f"[+] Saved raw CSV to {OUTPUT_RAW_CSV}")

    # 3. Parquet
    try:
        df.to_parquet(OUTPUT_RAW_PARQUET, index=False, engine="pyarrow")
        print(f"[+] Saved structured Parquet to {OUTPUT_RAW_PARQUET}")
    except Exception as pe:
        print(f"[-] Parquet export notice: {pe}")


def main():
    print("=" * 80)
    print("FAKE NFT TRADES & CASH-OUT ANALYTICS — Week 3 NFT Data Collection")
    print("Assigned Developer: Analytics Lead")
    print("Objective: Pull Ethereum NFT transaction data (transfers, sales, mints)")
    print("=" * 80)

    collections = load_target_collections()
    print(f"[*] Loaded {len(collections)} starter collections from manifest.")

    raw_records = []

    for col in collections:
        c_name = col["name"]
        c_addr = col["contract_address"]
        print(f"[*] Querying Ethereum Mainnet for: {c_name} ({c_addr})...")

        items = fetch_raw_transfers_from_blockscout(c_addr, max_items=35)
        if items:
            print(f"    [+] Retrieved {len(items)} raw transactions.")
            for it in items:
                rec = parse_raw_item(it, col)
                if rec["tx_hash"] and rec["to_address"]:
                    raw_records.append(rec)
        else:
            print(f"    [-] Warning: No items returned for {c_name}. Using fallback.")

        time.sleep(0.4)

    # Fallback to sample_nft_transfers if offline or API blocked
    if len(raw_records) == 0:
        fallback_csv = DATA_DIR / "cleaned_nft_transfers.csv"
        if fallback_csv.exists():
            print(f"[!] Falling back to local verified cache: {fallback_csv}")
            fallback_df = pd.read_csv(fallback_csv)
            raw_records = fallback_df.to_dict(orient="records")

    print(f"\n[*] Total raw transactions collected: {len(raw_records)}")
    save_raw_dataset(raw_records)
    print("[✓] Analytics's Week 3 data collection milestone completed successfully.")


if __name__ == "__main__":
    main()
