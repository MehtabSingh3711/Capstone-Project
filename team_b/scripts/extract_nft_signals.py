#!/usr/bin/env python3
"""
Week 4: NFT Signal Feature Engineering Engine
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Extracts and packages two key forensic signals per NFT trade on cleaned Ethereum transfers:
  1. Signal 1 (Analytics): Trade-Loop-Pattern Signal (Ping-Pong A -> B -> A on same token <= 48h)
  2. Signal 2 (Engineering): Shared Funding Ancestry Signal (Buyer & Seller share common funder within 2 hops)

Outputs a comprehensive, ML-ready feature table:
  - data/nft/nft_features_table.parquet
  - data/nft/nft_features_table.csv
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
import pandas as pd
import numpy as np
import networkx as nx

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "nft"
INPUT_PARQUET = DATA_DIR / "cleaned_nft_transfers.parquet"
INPUT_CSV = DATA_DIR / "cleaned_nft_transfers.csv"
OUTPUT_PARQUET = DATA_DIR / "nft_features_table.parquet"
OUTPUT_CSV = DATA_DIR / "nft_features_table.csv"
OUTPUT_VERIFIED_SAMPLES_JSON = DATA_DIR / "week4_verified_suspicious_samples.json"

PING_PONG_MAX_HOURS = 48.0
SHARED_FUNDER_HOPS = 2

# Protocol & Infrastructure Allowlist (Fix B8, B9, N11)
def _load_protocol_allowlist() -> dict[str, str]:
    config_file = Path(__file__).resolve().parent.parent / "config" / "protocols.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                return {k.lower(): v for k, v in cfg.get("protocols", {}).items()}
        except Exception as e:
            print(f"[!] Warning: Could not read {config_file}: {e}")
    return {
        "0x29469395eaf6f95920e59f858042f0e28d98a20b": "Blur: Blend Lending Router",
        "0x000000000000ad05ccc4f10045630fb830b95127": "Blur: Exchange 1.0",
        "0x39da4154b2dd0d82471b191a970391b40d423190": "Blur: Pool",
        "0xb2ecfe4e4f6138a66b29990e5579f64bf6895393": "Blur: Execution Delegate",
        "0x00000000000000adc04c56bf30ac9d3c0aaf14dc": "OpenSea: Seaport 1.5",
        "0x0000000000000068f116a894984e2db1123eb395": "OpenSea: Seaport 1.6",
        "0x00000000006c3852cbef3e08e8df289169ede581": "OpenSea: Seaport 1.1",
        "0x1e0049783f008a0085193e00003d00cd54003c71": "OpenSea: Conduit",
        "0x59728544b08ab483533076417fbbb2fd0b17ce3a": "LooksRare: Exchange",
        "0x0000000000e655fae4d56241588680f86b3b2c71": "LooksRare: Exchange V2",
        "0x74312363e45dc7983c72cc51697784c741814979": "X2Y2: Market",
        "0x49960769aa50b533aa628acdaa054bd5263d0d42": "Moonbirds: Nesting / Escrow Contract",
        "0x0000000000000000000000000000000000000000": "Null Address (Mint)",
        "0x000000000000000000000000000000000000dead": "Burn Address",
        "0x0000000000000000000000000000000000000001": "Burn Address 0x1",
    }

PROTOCOL_ALLOWLIST = _load_protocol_allowlist()


def load_dataset() -> pd.DataFrame:
    """Loads cleaned Ethereum NFT transfer dataset."""
    if INPUT_PARQUET.exists():
        df = pd.read_parquet(INPUT_PARQUET)
        print(f"[+] Loaded {len(df)} records from {INPUT_PARQUET.name}")
    elif INPUT_CSV.exists():
        df = pd.read_csv(INPUT_CSV)
        print(f"[+] Loaded {len(df)} records from {INPUT_CSV.name}")
    else:
        print(f"[!] Error: No cleaned transfer data found at {INPUT_PARQUET}")
        sys.exit(1)

    # Standardize types
    df["from_address"] = df["from_address"].astype(str).str.lower()
    df["to_address"] = df["to_address"].astype(str).str.lower()
    df["token_id"] = df["token_id"].astype(str)
    df["collection_id"] = df["collection_id"].astype(str)

    # Parse timestamps to pandas datetime
    if "timestamp_dt" not in df.columns:
        df["timestamp_dt"] = pd.to_datetime(df["timestamp_iso"], utc=True)

    return df.sort_values(by="timestamp_dt").reset_index(drop=True)


def build_funding_ancestry(df: pd.DataFrame, max_hops: int = 2) -> dict[str, set[str]]:
    """
    Builds peer counterparty graph. Excludes smart contract routers, marketplaces,
    and high-degree hub nodes (>10 transfers) from being misattributed as funding sources (Fix B8, B9).
    """
    # Identify high-degree infrastructure hubs
    counts = defaultdict(int)
    for _, row in df.iterrows():
        u = row["from_address"]
        v = row["to_address"]
        if u:
            counts[u] += 1
        if v:
            counts[v] += 1

    excluded_hubs = {addr for addr, cnt in counts.items() if cnt > 10} | set(PROTOCOL_ALLOWLIST.keys())

    direct_funders = defaultdict(set)
    for _, row in df.iterrows():
        u = row["from_address"]
        v = row["to_address"]
        if u and v and u != v and u not in excluded_hubs and v not in excluded_hubs:
            direct_funders[v].add(u)

    ancestry = defaultdict(set)
    for node, parents in direct_funders.items():
        ancestry[node].update(parents)
        if max_hops >= 2:
            for p in parents:
                if p in direct_funders:
                    ancestry[node].update(direct_funders[p])

    return ancestry


def extract_signals(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes Signal 1 (Trade Loop) and Signal 2 (Shared Funding Ancestry)
    and attaches them directly to each trade row.
    """
    print("[*] Engineering Signal 1 (Ping-Pong Trade Loops)...")
    print("[*] Engineering Signal 2 (Shared Funding Ancestry)...")

    ancestry = build_funding_ancestry(df, max_hops=SHARED_FUNDER_HOPS)

    # Signal 1 tracking structures
    # Map token_key -> list of past transfers (idx, from, to, timestamp_dt, tx_hash)
    token_history = defaultdict(list)

    # Results arrays
    is_ping_pong = [False] * len(df)
    ping_pong_duration_h = [np.nan] * len(df)
    ping_pong_partner = [""] * len(df)
    ping_pong_prev_tx = [""] * len(df)
    ping_pong_confidence = [0.0] * len(df)

    has_shared_funder = [False] * len(df)
    shared_funder_count = [0] * len(df)
    shared_funder_sample = [""] * len(df)
    shared_funder_confidence = [0.0] * len(df)

    combined_risk_score = [0.0] * len(df)
    flagged_signal_count = [0] * len(df)

    for i, row in df.iterrows():
        token_key = f"{row['collection_id']}:{row['token_id']}"
        curr_from = row["from_address"]
        curr_to = row["to_address"]
        curr_time = row["timestamp_dt"]
        curr_tx = row["tx_hash"]
        # Protocol exclusion check (Fix B9)
        if curr_from in PROTOCOL_ALLOWLIST or curr_to in PROTOCOL_ALLOWLIST:
            token_history[token_key].append((i, curr_from, curr_to, curr_time, curr_tx))
            continue

        # Signal 1: Check if this transfer completes an A -> B -> A loop
        history = token_history[token_key]
        loop_found = False
        best_loop = None

        for prev in reversed(history):
            prev_idx, prev_from, prev_to, prev_time, prev_tx = prev
            # A ping-pong loop occurs when current sender was previous recipient
            # and current recipient was previous sender: prev: (A -> B), curr: (B -> A)
            if prev_from == curr_to and prev_to == curr_from:
                delta_h = (curr_time - prev_time).total_seconds() / 3600.0
                if 0 <= delta_h <= PING_PONG_MAX_HOURS:
                    loop_found = True
                    best_loop = (prev_idx, prev_from, delta_h, prev_tx)
                    break

        if loop_found and best_loop:
            prev_idx, partner, delta_h, p_tx = best_loop
            conf = max(0.5, 1.0 - (delta_h / PING_PONG_MAX_HOURS))

            is_ping_pong[i] = True
            ping_pong_duration_h[i] = round(delta_h, 2)
            ping_pong_partner[i] = partner
            ping_pong_prev_tx[i] = p_tx
            ping_pong_confidence[i] = round(conf, 3)

            # Also flag the preceding leg if not already marked
            if not is_ping_pong[prev_idx]:
                is_ping_pong[prev_idx] = True
                ping_pong_duration_h[prev_idx] = round(delta_h, 2)
                ping_pong_partner[prev_idx] = curr_from
                ping_pong_prev_tx[prev_idx] = curr_tx
                ping_pong_confidence[prev_idx] = round(conf, 3)

        # Record this transfer into history
        token_history[token_key].append((i, curr_from, curr_to, curr_time, curr_tx))

        # Signal 2: Check shared funding ancestry between curr_from and curr_to
        if curr_from and curr_to and curr_from != curr_to:
            funders_from = ancestry.get(curr_from, set())
            funders_to = ancestry.get(curr_to, set())
            common_funders = (funders_from & funders_to) - {curr_from, curr_to}

            if common_funders:
                has_shared_funder[i] = True
                shared_funder_count[i] = len(common_funders)
                shared_funder_sample[i] = ";".join(list(common_funders)[:3])
                conf = min(0.95, 0.5 + 0.15 * len(common_funders))
                shared_funder_confidence[i] = round(conf, 3)

        # Combined composite signal score for Week 4
        s_count = int(is_ping_pong[i]) + int(has_shared_funder[i])
        flagged_signal_count[i] = s_count

        score = 0.0
        if is_ping_pong[i]:
            score += 55.0 * ping_pong_confidence[i]
        if has_shared_funder[i]:
            score += 45.0 * shared_funder_confidence[i]
        combined_risk_score[i] = round(min(100.0, score), 2)

    # Attach columns
    feat_df = df.copy()
    feat_df["signal_is_ping_pong_loop"] = is_ping_pong
    feat_df["signal_loop_duration_hours"] = ping_pong_duration_h
    feat_df["signal_ping_pong_counterparty"] = ping_pong_partner
    feat_df["signal_ping_pong_confidence"] = ping_pong_confidence

    feat_df["signal_has_shared_funder"] = has_shared_funder
    feat_df["signal_shared_funder_count"] = shared_funder_count
    feat_df["signal_shared_funder_sample"] = shared_funder_sample
    feat_df["signal_shared_funder_confidence"] = shared_funder_confidence

    feat_df["signals_flagged_count"] = flagged_signal_count
    feat_df["trade_risk_score"] = combined_risk_score
    feat_df["trade_risk_tier"] = feat_df["trade_risk_score"].apply(
        lambda s: "CRITICAL" if s >= 75 else ("HIGH" if s >= 50 else ("MEDIUM" if s >= 25 else "LOW"))
    )

    return feat_df


def select_verified_samples(df: pd.DataFrame) -> list[dict]:
    """
    Selects 5 concrete verified suspicious trades with full evidence
    as mandated by the Week 4 definition of done.
    """
    flagged = df[(df["signal_is_ping_pong_loop"]) | (df["signal_has_shared_funder"])].copy()
    flagged = flagged.sort_values(by="trade_risk_score", ascending=False)

    samples = []
    seen_tokens = set()

    for _, row in flagged.iterrows():
        token_key = f"{row['collection_name']} #{row['token_id']}"
        if token_key in seen_tokens:
            continue
        seen_tokens.add(token_key)

        samples.append({
            "sample_index": len(samples) + 1,
            "collection": row["collection_name"],
            "token_id": str(row["token_id"]),
            "tx_hash": row["tx_hash"],
            "block_number": int(row["block_number"]),
            "timestamp": row["timestamp_iso"],
            "from_address": row["from_address"],
            "to_address": row["to_address"],
            "is_ping_pong_loop": bool(row["signal_is_ping_pong_loop"]),
            "loop_duration_hours": float(row["signal_loop_duration_hours"]) if not np.isnan(row["signal_loop_duration_hours"]) else None,
            "has_shared_funder": bool(row["signal_has_shared_funder"]),
            "shared_funder_count": int(row["signal_shared_funder_count"]),
            "shared_funder_sample": row["signal_shared_funder_sample"].split(";") if row["signal_shared_funder_sample"] else [],
            "trade_risk_score": float(row["trade_risk_score"]),
            "trade_risk_tier": row["trade_risk_tier"],
            "forensic_rationale": (
                f"Trade exhibits elevated manipulation risk. "
                + (f"Direct ping-pong back-and-forth loop completed in {row['signal_loop_duration_hours']:.1f} hours with counterparty {row['signal_ping_pong_counterparty'][:10]}... " if row["signal_is_ping_pong_loop"] else "")
                + (f"Counterparties share {row['signal_shared_funder_count']} common funding ancestor wallet(s) within 2 hops (Sybil pattern). " if row["signal_has_shared_funder"] else "")
            ).strip(),
        })

        if len(samples) >= 5:
            break

    return samples


def main():
    print("=" * 80)
    print("WEEK 4: NFT SIGNALS & FEATURE TABLE GENERATOR (CORE ANALYTICS)")
    print("Capstone: Cross-Chain Crypto Risk Analytics Platform")
    print("=" * 80)

    df = load_dataset()
    feat_df = extract_signals(df)

    # Save outputs
    # 1. Parquet
    feat_df.to_parquet(OUTPUT_PARQUET, index=False)
    print(f"[+] Saved ML-ready feature table to {OUTPUT_PARQUET}")

    # 2. CSV
    feat_df.to_csv(OUTPUT_CSV, index=False)
    print(f"[+] Saved CSV feature table to {OUTPUT_CSV}")

    # 3. Verified Suspicious Samples (Week 4 DoD)
    samples = select_verified_samples(feat_df)
    with open(OUTPUT_VERIFIED_SAMPLES_JSON, "w", encoding="utf-8") as f:
        json.dump(samples, f, indent=2)
    print(f"[+] Exported {len(samples)} verified suspicious trade cases to {OUTPUT_VERIFIED_SAMPLES_JSON}")

    # Print summary
    print("\n" + "=" * 80)
    print("WEEK 4 FEATURE TABLE STATISTICAL SUMMARY")
    print("=" * 80)
    print(f"  Total Trades Processed:           {len(feat_df)}")
    print(f"  Trades with Ping-Pong Loop:       {feat_df['signal_is_ping_pong_loop'].sum()} ({feat_df['signal_is_ping_pong_loop'].mean()*100:.1f}%)")
    print(f"  Trades with Shared Funder:        {feat_df['signal_has_shared_funder'].sum()} ({feat_df['signal_has_shared_funder'].mean()*100:.1f}%)")
    print(f"  Trades with Both Signals:         {(feat_df['signal_is_ping_pong_loop'] & feat_df['signal_has_shared_funder']).sum()}")
    print(f"  CRITICAL Risk Trades (Score >= 75): {(feat_df['trade_risk_tier'] == 'CRITICAL').sum()}")
    print(f"  HIGH Risk Trades (50 <= Score < 75): {(feat_df['trade_risk_tier'] == 'HIGH').sum()}")
    print(f"  MEDIUM Risk Trades:                {(feat_df['trade_risk_tier'] == 'MEDIUM').sum()}")
    print(f"  LOW Risk Trades:                   {(feat_df['trade_risk_tier'] == 'LOW').sum()}")

    print("\n[+] Top Verified Suspicious Samples:")
    for s in samples:
        print(f"  • Case #{s['sample_index']}: {s['collection']} #{s['token_id']} | Score: {s['trade_risk_score']} ({s['trade_risk_tier']})")
        print(f"    Tx: {s['tx_hash'][:18]}... | {s['forensic_rationale']}")

    print("\n[✓] Week 4 Deliverables completed successfully.")


if __name__ == "__main__":
    main()
