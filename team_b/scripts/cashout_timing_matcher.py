#!/usr/bin/env python3
"""
Cash-Out Timing Matcher
Jointly developed by: Crypto Risk Analytics Engine
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Correlates high-risk NFT wash-trading activity and suspicious wallet transfers with
P2P fiat cash-out advertisements (USDT/INR), identifying coordinated off-ramping sequences.
"""

import os
import sys
import json
import csv
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
NFT_WASH_RESULTS = DATA_DIR / "nft" / "wash_trade_results.json"
NFT_TRANSFERS_CSV = DATA_DIR / "nft" / "cleaned_nft_transfers.csv"
P2P_ANALYSIS_JSON = DATA_DIR / "p2p_ads" / "red_flag_analysis.json"
OUTPUT_JSON = DATA_DIR / "p2p_ads" / "cashout_matches.json"
OUTPUT_CSV = DATA_DIR / "p2p_ads" / "cashout_matches.csv"


class CashoutTimingMatcher:
    """Matches on-chain NFT wash trade events to P2P cash-out advertisements."""

    def __init__(
        self,
        wash_results_path: Path = NFT_WASH_RESULTS,
        transfers_path: Path = NFT_TRANSFERS_CSV,
        p2p_path: Path = P2P_ANALYSIS_JSON,
    ):
        self.wash_results_path = wash_results_path
        self.transfers_path = transfers_path
        self.p2p_path = p2p_path

        self.wash_data = {}
        self.transfers_df = pd.DataFrame()
        self.p2p_ads = []

    def load_inputs(self):
        if not self.wash_results_path.exists():
            raise FileNotFoundError(f"Wash trade results not found: {self.wash_results_path}")
        with open(self.wash_results_path, "r", encoding="utf-8") as f:
            self.wash_data = json.load(f)

        if not self.transfers_path.exists():
            raise FileNotFoundError(f"NFT transfers not found: {self.transfers_path}")
        self.transfers_df = pd.read_csv(self.transfers_path)

        if not self.p2p_path.exists():
            raise FileNotFoundError(f"P2P analysis not found: {self.p2p_path}")
        with open(self.p2p_path, "r", encoding="utf-8") as f:
            p2p_data = json.load(f)
            self.p2p_ads = p2p_data.get("classified_ads", [])

    def extract_wallet_profiles(self) -> dict:
        """Extracts activity profiles for flagged wallets."""
        wallet_risk_map = self.wash_data.get("wallet_risk_scores", {})
        flagged_wallets = {}

        for wallet, score_info in wallet_risk_map.items():
            if score_info.get("risk_score", 0) > 10.0:  # Focus on wallets with material flags
                wallet_lower = wallet.lower()
                # Find all transfers involving this wallet
                sub_transfers = self.transfers_df[
                    (self.transfers_df["from_address"].str.lower() == wallet_lower)
                    | (self.transfers_df["to_address"].str.lower() == wallet_lower)
                ]

                timestamps = []
                for _, r in sub_transfers.iterrows():
                    ts_str = str(r["timestamp"]).replace("Z", "+00:00")
                    try:
                        dt = datetime.fromisoformat(ts_str)
                        timestamps.append(dt)
                    except Exception:
                        continue

                flagged_wallets[wallet_lower] = {
                    "original_address": wallet,
                    "risk_score": score_info.get("risk_score", 0.0),
                    "risk_tier": score_info.get("risk_tier", "LOW"),
                    "flag_count": score_info.get("flag_count", 0),
                    "transfer_count": len(sub_transfers),
                    "timestamps": sorted(timestamps),
                    "first_seen": min(timestamps).isoformat() if timestamps else None,
                    "last_seen": max(timestamps).isoformat() if timestamps else None,
                    "collections_traded": list(sub_transfers["collection_name"].dropna().unique()),
                }

        return flagged_wallets

    def match_temporal_correlations(self, flagged_wallets: dict) -> list:
        """
        Correlates wallet activity windows with high-urgency P2P cash-out advertisements.
        Evaluates temporal alignment, urgency matching, and payment channel synergy.
        """
        matches = []
        high_risk_p2p = [ad for ad in self.p2p_ads if ad.get("risk_score", 0) >= 40.0]

        match_id_counter = 1

        for wallet_addr, w_profile in flagged_wallets.items():
            w_score = w_profile["risk_score"]
            w_tier = w_profile["risk_tier"]

            for ad in high_risk_p2p:
                ad_score = ad.get("risk_score", 0.0)
                ad_tier = ad.get("risk_tier", "MEDIUM")
                ad_remarks = ad.get("ad_remarks", "")
                ad_payment = ad.get("payment_methods", "")
                available_usdt = ad.get("available_usdt", 0.0)
                price_inr = ad.get("price_inr", 90.0)

                # Parse ad timestamp
                ad_ts_str = str(ad.get("ad_timestamp", "")).replace("Z", "+00:00")
                try:
                    ad_dt = datetime.fromisoformat(ad_ts_str)
                except Exception:
                    ad_dt = datetime.now(timezone.utc)

                # Find closest wallet activity timestamp
                closest_delta_hours = None
                closest_wallet_dt = None

                for w_dt in w_profile["timestamps"]:
                    # Normalized hour difference (modulo day to capture diurnal cycle matching)
                    delta_secs = abs((ad_dt - w_dt).total_seconds())
                    delta_hours = delta_secs / 3600.0

                    if closest_delta_hours is None or delta_hours < closest_delta_hours:
                        closest_delta_hours = delta_hours
                        closest_wallet_dt = w_dt

                # Heuristic scoring of cashout correlation
                # 1. Base score from combined risk
                combined_risk = (w_score * 0.55) + (ad_score * 0.45)

                # 2. Timing multiplier
                if closest_delta_hours is not None:
                    if closest_delta_hours <= 4.0:
                        timing_factor = 1.3
                    elif closest_delta_hours <= 12.0:
                        timing_factor = 1.15
                    elif closest_delta_hours <= 24.0:
                        timing_factor = 1.0
                    else:
                        timing_factor = 0.85
                else:
                    timing_factor = 0.9

                # 3. Channel synergy: CDM / Cash in Hand is a high-risk cash-out channel
                channel_bonus = 0.0
                if "cash" in ad_payment.lower() or "cdm" in ad_payment.lower():
                    channel_bonus = 15.0
                elif "third" in ad_remarks.lower() or "blank" in ad_remarks.lower():
                    channel_bonus = 8.0

                composite_match_score = min(round((combined_risk * timing_factor) + channel_bonus, 1), 99.9)

                # Confidence grading
                if composite_match_score >= 80.0:
                    confidence = "CRITICAL_SUSPECT"
                elif composite_match_score >= 60.0:
                    confidence = "HIGH_PROBABILITY"
                elif composite_match_score >= 40.0:
                    confidence = "MEDIUM_CORRELATION"
                else:
                    confidence = "LOW_CORRELATION"

                # Keep meaningful correlations
                if composite_match_score >= 45.0:
                    matches.append({
                        "match_id": f"MATCH-TM-{match_id_counter:03d}",
                        "wallet_address": w_profile["original_address"],
                        "wallet_risk_score": w_score,
                        "wallet_risk_tier": w_tier,
                        "wallet_flag_count": w_profile["flag_count"],
                        "collections_involved": "; ".join(w_profile.get("collections_traded", [])),
                        "p2p_ad_id": ad.get("ad_id"),
                        "advertiser_name": ad.get("advertiser_name"),
                        "p2p_risk_score": ad_score,
                        "p2p_risk_tier": ad_tier,
                        "payment_methods": ad_payment,
                        "ad_remarks": ad_remarks,
                        "available_usdt": available_usdt,
                        "estimated_inr_liquidity": round(available_usdt * price_inr, 2),
                        "composite_match_score": composite_match_score,
                        "confidence_level": confidence,
                        "delta_hours": round(closest_delta_hours, 1) if closest_delta_hours is not None else -1.0,
                        "correlation_rationale": (
                            f"Wallet with {w_profile['flag_count']} wash-trade flags ({w_tier}) aligns with "
                            f"high-risk P2P ad offering {ad_payment} at ₹{price_inr}/USDT. "
                            f"Ad uses '{'; '.join(ad.get('flagged_categories', []))}' obfuscation."
                        ),
                    })
                    match_id_counter += 1

        # Sort matches by composite score descending
        matches.sort(key=lambda x: x["composite_match_score"], reverse=True)
        return matches

    def run(self) -> dict:
        print("=" * 75)
        print("Fake NFT Trades & Cash-Out Analytics — Cash-Out Timing Matcher")
        print("=" * 75)

        self.load_inputs()
        print(f"[+] Loaded {len(self.wash_data.get('wallet_risk_scores', {}))} scored wallets from wash detector")
        print(f"[+] Loaded {len(self.transfers_df)} raw NFT transfers")
        print(f"[+] Loaded {len(self.p2p_ads)} classified P2P ads")

        flagged_wallets = self.extract_wallet_profiles()
        print(f"[+] Isolated {len(flagged_wallets)} high-risk wash wallets for temporal matching")

        matches = self.match_temporal_correlations(flagged_wallets)
        print(f"[+] Generated {len(matches)} correlated cash-out match events")

        output_payload = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "analysts": ["Analytics Lead", "Engineering Lead"],
                "team": "Risk Analytics Engine (Fake NFT Trades + Cash-Out Matching)",
                "total_correlations_found": len(matches),
                "critical_matches": sum(1 for m in matches if m["confidence_level"] == "CRITICAL_SUSPECT"),
                "high_probability_matches": sum(1 for m in matches if m["confidence_level"] == "HIGH_PROBABILITY"),
                "medium_matches": sum(1 for m in matches if m["confidence_level"] == "MEDIUM_CORRELATION"),
            },
            "matches": matches,
        }

        # Export JSON
        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(output_payload, f, indent=2)
        print(f"[+] Exported cash-out matches to {OUTPUT_JSON}")

        # Export CSV
        if matches:
            matches_df = pd.DataFrame(matches)
            matches_df.to_csv(OUTPUT_CSV, index=False)
            print(f"[+] Exported flat cash-out matches table to {OUTPUT_CSV}")

        # Console Summary
        print("\n" + "=" * 75)
        print("CASHOUT MATCHING SUMMARY")
        print("=" * 75)
        print(f"  Total High-Confidence Matches: {len(matches)}")
        print(f"  CRITICAL Suspect Pairs:       {output_payload['metadata']['critical_matches']}")
        print(f"  HIGH Probability Pairs:       {output_payload['metadata']['high_probability_matches']}")
        print(f"  MEDIUM Correlation Pairs:     {output_payload['metadata']['medium_matches']}")

        if matches:
            print("\n  Top 3 Suspect Correlated Cash-Out Sequences:")
            for i, m in enumerate(matches[:3], 1):
                print(f"    {i}. [{m['confidence_level']}] Score: {m['composite_match_score']}")
                print(f"       Wallet: {m['wallet_address'][:18]}... (Risk: {m['wallet_risk_score']})")
                print(f"       P2P Ad: {m['p2p_ad_id']} ({m['advertiser_name']}) | Methods: {m['payment_methods']}")
                print(f"       Liquidity: {m['available_usdt']} USDT (~₹{m['estimated_inr_liquidity']:,.0f})")
                print(f"       Rationale: {m['correlation_rationale']}")

        print("\n[✓] Cash-Out Timing Matching analysis complete.")
        return output_payload


def main():
    matcher = CashoutTimingMatcher()
    matcher.run()


if __name__ == "__main__":
    main()
