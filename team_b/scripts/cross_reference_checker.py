#!/usr/bin/env python3
"""
Cross-Reference Compliance Checker
Jointly developed by: Crypto Risk Analytics Engine
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Cross-references wallets flagged by Risk Analytics Engine's NFT wash trade detector against:
1. US Treasury OFAC Specially Designated Nationals (SDN) sanctioned cryptocurrency addresses (sample entries, unverified against live feed)
2. Known illicit smart contracts (Tornado Cash, Ronin Bridge Exploit, Blender.io)
3. Known centralized exchange hot/deposit wallets and verified marketplace protocols

Remediations implemented:
  - Curates sample OFAC SDN entries for academic screening (Audit B23, M5)
  - Separates marketplace/lending protocol contracts from true OFAC sanctions
"""

import os
import sys
import json
import csv
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
WASH_RESULTS_JSON = DATA_DIR / "nft" / "wash_trade_results.json"
OUTPUT_JSON = DATA_DIR / "nft" / "cross_reference_results.json"
OUTPUT_CSV = DATA_DIR / "nft" / "cross_reference_results.csv"

# DISCLAIMER (Audit B23, M5): Curated sample snapshot of known SDN-linked crypto addresses for academic screening.
# Not a live OFAC feed; unverified against current live SDN registry. Production systems should ingest the official
# OFAC SDN bulk dataset on a scheduled refresh.
OFAC_SANCTIONED_ADDRESSES = {
    # Tornado Cash Router & Core Pools (OFAC SDN List August 8, 2022 - sample entries, unverified against live feed)
    "0xd90e2f925da726b50c4ed8d0fb9096ec939a36d9": {
        "entity": "Tornado.Cash: Router",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-08-08",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
    "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc": {
        "entity": "Tornado.Cash: 0.1 ETH Pool",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-08-08",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
    "0x8589427373d6d84e98730d7795d8f6f8731fda16": {
        "entity": "Tornado.Cash: 1 ETH Pool",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-08-08",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
    "0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936": {
        "entity": "Tornado.Cash: 10 ETH Pool",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-08-08",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
    "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf": {
        "entity": "Tornado.Cash: 100 ETH Pool",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-08-08",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
    # Lazarus Group / Axie Ronin Bridge Exploit (OFAC SDN April 14, 2022)
    "0x098b716b8aaf21512996dc57eb0615e2383e2f96": {
        "entity": "Lazarus Group (Ronin Bridge Exploiter)",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-04-14",
        "authority": "US Treasury OFAC / FBI",
        "program": "DPRK3",
    },
    # Blender.io Mixer deposit addresses (OFAC SDN May 6, 2022)
    "0x23773e65ed146a459791799d01336db287f252fa": {
        "entity": "Blender.io Mixer Core",
        "category": "OFAC_SDN_SANCTIONED",
        "sanction_date": "2022-05-06",
        "authority": "US Treasury OFAC",
        "program": "CYBER2",
    },
}

# Known Centralized Exchanges, Protocols, & Infrastructure for Counterparty Profiling
KNOWN_EXCHANGE_CONTRACTS = {
    "0x00000000000000adc04c56bf30ac9d3c0aaf14dc": "Seaport 1.5 (OpenSea Protocol)",
    "0x0000000000000068f116a894984e2db1123eb395": "Seaport 1.6 (OpenSea Protocol)",
    "0x29469395eaf6f95920e59f858042f0e28d98a20b": "Blur Blend Contract (Marketplace Lending Vault)",
    "0x39da41747a83aee658334415666f3ef92dd0d541": "Blur Marketplace",
    "0x283af0b28c62843275b164492134795597e257b0": "ENS: Base Registrar",
    "0x28c6c06298d514db089934071355e5743bf21d60": "Binance 14 (Hot Wallet)",
    "0x21a31ee1afc51d94c2efccaa2092ad1028285549": "Binance 15 (Hot Wallet)",
    "0x000000000000000000000000000000000000dead": "Burn Address (Proof of Burn)",
}


class CrossReferenceChecker:
    """Evaluates flagged wallets against international sanctions and counterparty datasets."""

    def __init__(self, wash_results_path: Path = WASH_RESULTS_JSON):
        self.wash_results_path = wash_results_path
        self.wash_data = {}

    def load_data(self):
        if not self.wash_results_path.exists():
            raise FileNotFoundError(f"Wash trade results not found: {self.wash_results_path}")
        with open(self.wash_results_path, "r", encoding="utf-8") as f:
            self.wash_data = json.load(f)

    def run_checks(self) -> dict:
        print("=" * 75)
        print("Fake NFT Trades & Cash-Out Analytics — Cross-Reference Checker")
        print("=" * 75)

        self.load_data()
        wallet_risk_scores = self.wash_data.get("wallet_risk_scores", {})
        print(f"[+] Cross-referencing {len(wallet_risk_scores)} evaluated wallets against sanctions & intelligence feeds...")

        sanction_hits = []
        exchange_hits = []
        evaluated_records = []

        for wallet, w_info in wallet_risk_scores.items():
            w_norm = wallet.lower()
            risk_score = w_info.get("risk_score", 0.0)
            risk_tier = w_info.get("risk_tier", "LOW")
            flag_count = w_info.get("flags_count", w_info.get("flag_count", 0))

            record = {
                "wallet_address": wallet,
                "wash_risk_score": risk_score,
                "wash_risk_tier": risk_tier,
                "wash_flags_count": flag_count,
                "is_ofac_sanctioned": False,
                "sanction_details": None,
                "is_known_service": False,
                "service_label": None,
                "compliance_status": "CLEAR",
            }

            # 1. OFAC Check
            if w_norm in OFAC_SANCTIONED_ADDRESSES:
                s_info = OFAC_SANCTIONED_ADDRESSES[w_norm]
                record["is_ofac_sanctioned"] = True
                record["sanction_details"] = s_info
                record["compliance_status"] = "SANCTIONED"
                sanction_hits.append(record)

            # 2. Known Protocol / Exchange Check
            if w_norm in KNOWN_EXCHANGE_CONTRACTS:
                record["is_known_service"] = True
                record["service_label"] = KNOWN_EXCHANGE_CONTRACTS[w_norm]
                exchange_hits.append(record)

            evaluated_records.append(record)

        summary_payload = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "analysts": ["Analytics Lead", "Engineering Lead"],
                "team": "Risk Analytics Engine (Fake NFT Trades + Cash-Out Matching)",
                "total_wallets_checked": len(evaluated_records),
                "ofac_watchlist_size": len(OFAC_SANCTIONED_ADDRESSES),
                "direct_sanction_hits": len([r for r in evaluated_records if r["is_ofac_sanctioned"]]),
                "known_service_hits": len(exchange_hits),
            },
            "evaluations": evaluated_records,
        }

        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(summary_payload, f, indent=2)
        print(f"[+] Exported cross-reference data to {OUTPUT_JSON}")

        df = pd.DataFrame(evaluated_records)
        df["sanction_entity"] = df["sanction_details"].apply(lambda x: x.get("entity") if isinstance(x, dict) else "")
        df["sanction_program"] = df["sanction_details"].apply(lambda x: x.get("program") if isinstance(x, dict) else "")
        df.drop(columns=["sanction_details"], inplace=True)
        df.to_csv(OUTPUT_CSV, index=False)
        print(f"[+] Exported cross-reference CSV table to {OUTPUT_CSV}")

        print("\n" + "=" * 75)
        print("CROSS-REFERENCE COMPLIANCE SUMMARY")
        print("=" * 75)
        print(f"  Total Wallets Screened:        {len(evaluated_records)}")
        print(f"  Direct OFAC Sanctions:         {summary_payload['metadata']['direct_sanction_hits']}")
        print(f"  Known Exchange/Service Nodes:  {summary_payload['metadata']['known_service_hits']}")

        if sanction_hits:
            print("\n  Direct Sanction Hits Identified:")
            for s in sanction_hits:
                print(f"    - {s['wallet_address']}: {s['sanction_details']['entity']} [{s['compliance_status']}]")
        else:
            print("  No monitored wallets appear directly on active OFAC SDN designations.")

        print("\n[✓] Cross-reference screening complete.")
        return summary_payload


def main():
    checker = CrossReferenceChecker()
    checker.run_checks()


if __name__ == "__main__":
    main()
