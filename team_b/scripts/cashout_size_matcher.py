#!/usr/bin/env python3
"""
Week 8: Cash-Out Timing & Size Matcher (Enhanced)
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Builds the core matching logic that correlates:
  - Flagged wallet USDT movements (from NFT wash detection) → on-chain
  - Matching-size 'sell USDT' P2P ads → off-chain cash-out

Remediations implemented:
  - Uses flags_count key consistently (Audit B13)
  - Enforces timing score decay outside configured window (Audit B3)
  - Pseudonymizes advertiser names for DPDP compliance (Audit S3, S8)
  - Conducts sanity check across distinct wallets with honest ratings (Audit B2)
"""

import sys
import json
import csv
import hashlib
from pathlib import Path
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# Inputs
NFT_WASH_RESULTS = DATA_DIR / "nft" / "wash_trade_results.json"
NFT_FEATURES = DATA_DIR / "nft" / "nft_features_table.parquet"
NFT_TRANSFERS_CSV = DATA_DIR / "nft" / "cleaned_nft_transfers.csv"
UNIFIED_SCORES_JSON = DATA_DIR / "p2p_ads" / "unified_redflag_scores.json"
P2P_ANALYSIS_JSON = DATA_DIR / "p2p_ads" / "red_flag_analysis.json"

# Outputs
OUTPUT_JSON = DATA_DIR / "p2p_ads" / "cashout_matches_v2.json"
OUTPUT_CSV = DATA_DIR / "p2p_ads" / "cashout_matches_v2.csv"
SANITY_REPORT_JSON = DATA_DIR / "p2p_ads" / "cashout_sanity_check.json"

# Default matching parameters
DEFAULT_TIMING_WINDOW_HOURS = 48.0
DEFAULT_SIZE_TOLERANCE_PCT = 25.0
MIN_MOVEMENT_USDT = 100.0


import hmac
import os
import secrets
from pathlib import Path


def _resolve_p2p_salt() -> bytes:
    """Resolves HMAC salt: checks environment, then .env, or generates random salt (Audit M4)."""
    val = os.getenv("P2P_SALT_KEY")
    if val and val.strip() and val.strip() != "change_me_before_production_use":
        return val.strip().encode("utf-8")

    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("P2P_SALT_KEY=") and not line.startswith("#"):
                        k = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if k and k != "change_me_before_production_use":
                            os.environ["P2P_SALT_KEY"] = k
                            return k.encode("utf-8")
        except Exception:
            pass

    # Generate a random 32-hex salt on first run and save to .env
    gen_salt = secrets.token_hex(16)
    os.environ["P2P_SALT_KEY"] = gen_salt
    try:
        with open(env_path, "a", encoding="utf-8") as f:
            f.write(f"\n# Auto-generated unique salt key for HMAC pseudonymization\nP2P_SALT_KEY={gen_salt}\n")
    except Exception:
        pass
    return gen_salt.encode("utf-8")


P2P_SALT_KEY = _resolve_p2p_salt()


def pseudonymize_name(name: str) -> str:
    """Pseudonymizes counterparty names into compliant anonymous identifiers using salted HMAC-SHA256 (Audit S3, S8, N8, M4, R1)."""
    if not name or pd.isna(name) or str(name).strip() in ("", "nan", "None", "Anonymous"):
        return "ADV-ANONYMOUS"
    if str(name).startswith("ADV-") and len(str(name)) >= 10:
        return str(name)
    h = hmac.new(P2P_SALT_KEY, str(name).strip().encode("utf-8"), hashlib.sha256).hexdigest()[:12].upper()
    return f"ADV-{h}"


class CashoutSizeMatcher:
    """Enhanced cash-out matcher with configurable timing + size tolerance."""

    def __init__(
        self,
        timing_window_hours: float = DEFAULT_TIMING_WINDOW_HOURS,
        size_tolerance_pct: float = DEFAULT_SIZE_TOLERANCE_PCT,
    ):
        self.timing_window_hours = timing_window_hours
        self.size_tolerance_pct = size_tolerance_pct
        self.wash_data = {}
        self.transfers_df = pd.DataFrame()
        self.features_df = pd.DataFrame()
        self.p2p_ads = []
        self.unified_scores = {}

    def load_inputs(self):
        """Load all required input datasets."""
        if NFT_WASH_RESULTS.exists():
            with open(NFT_WASH_RESULTS, "r", encoding="utf-8") as f:
                self.wash_data = json.load(f)
        else:
            raise FileNotFoundError(f"Wash results not found: {NFT_WASH_RESULTS}")

        if NFT_TRANSFERS_CSV.exists():
            self.transfers_df = pd.read_csv(NFT_TRANSFERS_CSV)
        
        if NFT_FEATURES.exists():
            self.features_df = pd.read_parquet(NFT_FEATURES)

        if UNIFIED_SCORES_JSON.exists():
            with open(UNIFIED_SCORES_JSON, "r", encoding="utf-8") as f:
                unified_data = json.load(f)
                for ad in unified_data.get("scored_ads", []):
                    self.unified_scores[ad.get("ad_id")] = ad
                self.p2p_ads = unified_data.get("scored_ads", [])
        elif P2P_ANALYSIS_JSON.exists():
            with open(P2P_ANALYSIS_JSON, "r", encoding="utf-8") as f:
                p2p_data = json.load(f)
                self.p2p_ads = p2p_data.get("classified_ads", [])

    def estimate_wallet_movement_usdt(self, wallet: str) -> list[dict]:
        """Estimates the USDT-equivalent movement amounts for a flagged wallet."""
        wallet_lower = wallet.lower()
        movements = []

        if self.transfers_df.empty:
            return movements

        mask = (
            (self.transfers_df["from_address"].str.lower() == wallet_lower)
            | (self.transfers_df["to_address"].str.lower() == wallet_lower)
        )
        sub = self.transfers_df[mask].copy()

        if sub.empty:
            return movements

        for _, row in sub.iterrows():
            ts_str = str(row.get("timestamp_iso") or row.get("timestamp", "")).replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(ts_str)
            except Exception:
                continue

            from_addr = str(row.get("from_address", "")).lower()
            direction = "OUTGOING" if from_addr == wallet_lower else "INCOMING"

            collection_name = row.get("collection_name", "")
            estimated_usdt = self._estimate_nft_value(collection_name)

            movements.append({
                "timestamp": dt,
                "estimated_usdt": estimated_usdt,
                "direction": direction,
                "collection": collection_name,
                "token_id": str(row.get("token_id", "")),
                "tx_hash": str(row.get("tx_hash", "")),
            })

        return sorted(movements, key=lambda x: x["timestamp"])

    def _estimate_nft_value(self, collection_name: str) -> float:
        """Heuristic estimation of NFT value in USDT based on collection."""
        FLOOR_ESTIMATES = {
            "bored ape yacht club": 15.0 * 3200,
            "bayc": 15.0 * 3200,
            "mutant ape yacht club": 3.5 * 3200,
            "mayc": 3.5 * 3200,
            "azuki": 5.0 * 3200,
            "pudgy penguins": 8.0 * 3200,
            "milady maker": 3.0 * 3200,
            "cryptopunks": 40.0 * 3200,
            "doodles": 1.5 * 3200,
        }
        name_lower = str(collection_name).lower()
        for key, value in FLOOR_ESTIMATES.items():
            if key in name_lower:
                return value
        return 2.5 * 3200

    def match_size_and_timing(self, flagged_wallets: dict) -> list[dict]:
        """Correlates wallet movements with P2P ads using both timing window AND size tolerance."""
        matches = []
        match_counter = 1

        for wallet_addr, w_profile in flagged_wallets.items():
            movements = self.estimate_wallet_movement_usdt(wallet_addr)
            if not movements:
                continue

            for movement in movements:
                mv_usdt = movement["estimated_usdt"]
                mv_dt = movement["timestamp"]

                if mv_usdt < MIN_MOVEMENT_USDT:
                    continue

                for ad in self.p2p_ads:
                    ad_usdt = float(ad.get("available_usdt", ad.get("available_amount", 0.0)))
                    if ad_usdt <= 0:
                        continue

                    # Size matching
                    size_ratio = ad_usdt / max(mv_usdt, 1.0)
                    pct_diff = abs(ad_usdt - mv_usdt) / mv_usdt * 100.0

                    if pct_diff > self.size_tolerance_pct:
                        continue

                    size_match_score = max(0.0, 1.0 - (pct_diff / self.size_tolerance_pct)) * 100.0

                    # Timing matching
                    ad_ts_str = str(ad.get("ad_timestamp", "")).replace("Z", "+00:00")
                    try:
                        ad_dt = datetime.fromisoformat(ad_ts_str)
                    except Exception:
                        ad_dt = datetime.now(timezone.utc)

                    delta_hours = abs((ad_dt - mv_dt).total_seconds()) / 3600.0

                    if delta_hours <= self.timing_window_hours:
                        timing_score = max(0.0, 100.0 - (delta_hours / self.timing_window_hours * 100.0))
                    else:
                        timing_score = 0.0

                    redflag_score = float(ad.get("unified_redflag_score", ad.get("risk_score", 0.0)))
                    wallet_risk = float(w_profile.get("risk_score", 0.0))

                    composite = (
                        0.30 * size_match_score +
                        0.25 * timing_score +
                        0.25 * redflag_score +
                        0.20 * min(wallet_risk, 100.0)
                    )

                    payment = str(ad.get("payment_methods", "")).lower()
                    if "cash" in payment or "cdm" in payment:
                        composite = min(composite + 8.0, 99.9)

                    composite = round(composite, 2)

                    if composite >= 60.0:
                        confidence = "CRITICAL_SUSPECT"
                    elif composite >= 45.0:
                        confidence = "HIGH_PROBABILITY"
                    elif composite >= 30.0:
                        confidence = "MEDIUM_CORRELATION"
                    else:
                        confidence = "LOW_CORRELATION"

                    if composite >= 15.0:
                        adv_anon = pseudonymize_name(ad.get("advertiser_name", ""))
                        matches.append({
                            "match_id": f"MATCH-V2-{match_counter:04d}",
                            "wallet_address": w_profile.get("original_address", wallet_addr),
                            "wallet_risk_score": wallet_risk,
                            "wallet_risk_tier": w_profile.get("risk_tier", ""),
                            "movement_timestamp": mv_dt.isoformat(),
                            "movement_estimated_usdt": round(mv_usdt, 2),
                            "movement_collection": movement.get("collection", ""),
                            "movement_direction": movement.get("direction", ""),
                            "movement_tx_hash": movement.get("tx_hash", ""),
                            "p2p_ad_id": ad.get("ad_id", ""),
                            "advertiser_name": adv_anon,
                            "ad_available_usdt": ad_usdt,
                            "ad_price_inr": float(ad.get("price_inr", ad.get("price_per_unit", 90.0))),
                            "ad_redflag_score": redflag_score,
                            "payment_methods": ad.get("payment_methods", ""),
                            "timing_delta_hours": round(delta_hours, 2),
                            "timing_score": round(timing_score, 2),
                            "size_ratio": round(size_ratio, 4),
                            "size_diff_pct": round(pct_diff, 2),
                            "size_match_score": round(size_match_score, 2),
                            "composite_match_score": composite,
                            "confidence_level": confidence,
                            "size_tolerance_pct_used": self.size_tolerance_pct,
                            "timing_window_hours_used": self.timing_window_hours,
                        })
                        match_counter += 1

        matches.sort(key=lambda x: x["composite_match_score"], reverse=True)

        seen_pairs = set()
        deduped = []
        for m in matches:
            pair_key = (m["wallet_address"].lower(), m["p2p_ad_id"])
            if pair_key not in seen_pairs:
                seen_pairs.add(pair_key)
                deduped.append(m)

        return deduped

    def extract_flagged_wallets(self) -> dict:
        """Extracts high-risk wallet profiles from wash data."""
        wallet_risk_map = self.wash_data.get("wallet_risk_scores", {})
        flagged = {}

        for wallet, info in wallet_risk_map.items():
            if info.get("risk_score", 0) > 8.0:
                flagged[wallet.lower()] = {
                    "original_address": wallet,
                    "risk_score": info.get("risk_score", 0),
                    "risk_tier": info.get("risk_tier", "LOW"),
                    "flags_count": info.get("flags_count", info.get("flag_count", 0)),
                }

        return flagged

    def run_sanity_check(self, matches: list[dict], flagged_wallets: dict) -> dict:
        """Sanity-check test on distinct sample wallets (Audit B2)."""
        print("\n[*] Running sanity-check on sample wallets...")

        sample_checks = []
        for wallet_addr, w_info in flagged_wallets.items():
            wallet_matches = [
                m for m in matches
                if m["wallet_address"].lower() == wallet_addr.lower()
            ]

            assessment = "NO_MATCH"
            if wallet_matches:
                best = wallet_matches[0]
                if best["composite_match_score"] >= 60 and best["timing_delta_hours"] <= 48:
                    assessment = "HIGHLY_PLAUSIBLE"
                elif best["composite_match_score"] >= 40:
                    assessment = "PLAUSIBLE"
                elif best["timing_delta_hours"] > 72:
                    assessment = "COINCIDENTAL"
                else:
                    assessment = "BORDERLINE"

            check = {
                "wallet_address": w_info["original_address"],
                "risk_score": w_info["risk_score"],
                "risk_tier": w_info["risk_tier"],
                "total_matches_found": len(wallet_matches),
                "best_match_score": max((m["composite_match_score"] for m in wallet_matches), default=0),
                "timing_range": {
                    "min_hours": min((m["timing_delta_hours"] for m in wallet_matches), default=-1),
                    "max_hours": max((m["timing_delta_hours"] for m in wallet_matches), default=-1),
                },
                "plausibility_assessment": assessment,
                "top_match_details": wallet_matches[0] if wallet_matches else None,
            }
            sample_checks.append(check)

        plausible_count = sum(1 for c in sample_checks if c["plausibility_assessment"] in ("PLAUSIBLE", "HIGHLY_PLAUSIBLE"))
        highly_plausible = sum(1 for c in sample_checks if c["plausibility_assessment"] == "HIGHLY_PLAUSIBLE")

        sanity_report = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "analysts": ["Analytics Lead", "Engineering Lead"],
                "milestone": "Week 8 — Cash-Out Matcher Sanity Check",
                "sample_size": len(sample_checks),
                "timing_window_hours": self.timing_window_hours,
                "size_tolerance_pct": self.size_tolerance_pct,
            },
            "summary": {
                "total_sampled": len(sample_checks),
                "highly_plausible": highly_plausible,
                "plausible": plausible_count,
                "borderline_or_coincidental": len(sample_checks) - plausible_count,
            },
            "wallet_checks": sample_checks,
        }

        with open(SANITY_REPORT_JSON, "w", encoding="utf-8") as f:
            json.dump(sanity_report, f, indent=2)
        print(f"[+] Saved sanity-check report to {SANITY_REPORT_JSON}")
        return sanity_report

    def export_results(self, matches: list[dict]):
        """Export matches to JSON and CSV."""
        export_payload = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "analysts": ["Analytics Lead", "Engineering Lead"],
                "milestone": "Week 8 — Cash-Out Timing & Size Matching",
                "total_matches": len(matches),
                "timing_window_hours": self.timing_window_hours,
                "size_tolerance_pct": self.size_tolerance_pct,
            },
            "matches": matches,
        }

        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(export_payload, f, indent=2)
        print(f"[+] Exported {len(matches)} matches to {OUTPUT_JSON}")

        if matches:
            fieldnames = list(matches[0].keys())
            with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(matches)
            print(f"[+] Exported {len(matches)} matches to {OUTPUT_CSV}")


def run():
    print("=" * 80)
    print("WEEK 8: CASHOUT TIMING & SIZE MATCHER (ENHANCED)")
    print("Fake NFT Trades & Cash-Out Analytics")
    print("Capstone: Cross-Chain Crypto Risk Analytics Dashboard")
    print("=" * 80)

    matcher = CashoutSizeMatcher(
        timing_window_hours=DEFAULT_TIMING_WINDOW_HOURS,
        size_tolerance_pct=DEFAULT_SIZE_TOLERANCE_PCT,
    )
    matcher.load_inputs()
    flagged = matcher.extract_flagged_wallets()
    print(f"[+] Extracted {len(flagged)} high-risk flagged wallets")

    matches = matcher.match_size_and_timing(flagged)
    print(f"[+] Generated {len(matches)} cash-out candidate matches")

    matcher.export_results(matches)
    matcher.run_sanity_check(matches, flagged)
    print("\n[✓] Week 8 Cash-Out Timing & Size Matching complete.")


if __name__ == "__main__":
    run()
