#!/usr/bin/env python3
"""
Week 10: Dashboard Integration Data Contract & Schema Validator
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Deliverable:
  - Formalizes API & Data Contracts for Dashboard Integration.
  - Validates exports for Screen 4 (Fake NFT Trades) & Screen 5 (Cash-Out Match).
  - Generates data/api_contract_spec.json with OpenAPI-compatible schemas,
    field descriptions, expected data types, and mock payloads.

Remediations implemented:
  - Harmonizes pattern type enums between schema and detector output (Audit B13)
  - Eliminates personal/team names (Audit Sanitization)
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

NFT_WASH_JSON = DATA_DIR / "nft" / "wash_trade_results.json"
CASHOUT_PROD_JSON = DATA_DIR / "p2p_ads" / "cashout_matches_production.json"
CONTRACT_SPEC_JSON = DATA_DIR / "api_contract_spec.json"


# ==============================================================================
# Formal Schema Definitions (OpenAPI / JSON Schema standard)
# ==============================================================================

SCREEN_4_SCHEMA = {
    "title": "Screen4_NFTWashTradeFlag",
    "description": "Schema for individual detected wash-trade events rendered on Screen 4 heatmap & graph",
    "type": "object",
    "required": [
        "pattern_type", "severity", "confidence", "token_key",
        "collection_name", "token_id", "involved_wallets",
        "explanation"
    ],
    "properties": {
        "pattern_type": {
            "type": "string",
            "enum": ["PING_PONG_LOOP", "CLOSED_RING", "SHARED_FUNDER"]
        },
        "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "token_key": {"type": "string", "example": "doodles:7998"},
        "collection_id": {"type": "string", "example": "doodles"},
        "collection_name": {"type": "string", "example": "Doodles"},
        "token_id": {"type": "string", "example": "7998"},
        "wallet_a": {"type": "string", "pattern": "^0x[a-fA-F0-9]{40}$"},
        "wallet_b": {"type": "string", "pattern": "^0x[a-fA-F0-9]{40}$"},
        "involved_wallets": {
            "type": "array",
            "items": {"type": "string", "pattern": "^0x[a-fA-F0-9]{40}$"},
            "minItems": 2
        },
        "tx_hashes": {
            "type": "array",
            "items": {"type": "string", "pattern": "^0x[a-fA-F0-9]{64}$"}
        },
        "loop_duration_hours": {"type": "number", "minimum": 0.0},
        "explanation": {"type": "string"}
    }
}

SCREEN_5_SCHEMA = {
    "title": "Screen5_CashOutMatchEvent",
    "description": "Schema for correlated on-chain movement to off-chain P2P sell ad match rendered on Screen 5 timeline",
    "type": "object",
    "required": [
        "match_id", "wallet_address", "wallet_risk_score", "movement_amount_usdt",
        "p2p_ad_id", "p2p_ad_amount_usdt", "timing_gap_hours", "unified_redflag_score",
        "composite_match_score", "correlation_tier"
    ],
    "properties": {
        "match_id": {"type": "string", "example": "COM-00001"},
        "wallet_address": {"type": "string", "pattern": "^0x[a-fA-F0-9]{40}$"},
        "wallet_risk_score": {"type": "number", "minimum": 0.0, "maximum": 100.0},
        "wallet_risk_tier": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]},
        "onchain_tx_hash": {"type": "string", "pattern": "^0x[a-fA-F0-9]{64}$"},
        "nft_collection": {"type": "string", "example": "Bored Ape Yacht Club"},
        "token_id": {"type": "string", "example": "101"},
        "movement_amount_usdt": {"type": "number", "minimum": 0.0},
        "movement_timestamp": {"type": "string", "format": "date-time"},
        "p2p_ad_id": {"type": "string"},
        "advertiser_name": {"type": "string"},
        "p2p_ad_amount_usdt": {"type": "number", "minimum": 0.0},
        "p2p_price_inr": {"type": "number", "minimum": 0.0},
        "payment_methods": {"type": "array", "items": {"type": "string"}},
        "ad_remarks": {"type": "string"},
        "timing_gap_hours": {"type": "number"},
        "size_ratio": {"type": "number", "minimum": 0.0},
        "size_diff_pct": {"type": "number", "minimum": 0.0},
        "unified_redflag_score": {"type": "number", "minimum": 0.0, "maximum": 100.0},
        "unified_ad_risk_tier": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"]},
        "ml_classifier_probability": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "dominant_text_signal": {"type": "string"},
        "composite_match_score": {"type": "number", "minimum": 0.0, "maximum": 100.0},
        "correlation_tier": {
            "type": "string",
            "enum": ["CRITICAL_CORRELATION", "HIGH_CORRELATION", "MEDIUM_CORRELATION", "LOW_CORRELATION"]
        }
    }
}


class DashboardContractValidator:
    """Validates Risk Analytics Engine datasets against schemas agreed upon with Dashboard Integration."""

    def __init__(self):
        self.validation_results = {
            "screen_4_nft_flags": {"status": "PENDING", "records_validated": 0, "errors": []},
            "screen_5_cashout_matches": {"status": "PENDING", "records_validated": 0, "errors": []},
        }

    def validate_screen_4_dataset(self) -> bool:
        """Validates wash trade results against Screen 4 schema."""
        if not NFT_WASH_JSON.exists():
            self.validation_results["screen_4_nft_flags"]["errors"].append("wash_trade_results.json not found")
            self.validation_results["screen_4_nft_flags"]["status"] = "FAILED"
            return False

        with open(NFT_WASH_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)

        flags = data.get("flags", [])
        errors = []
        required = SCREEN_4_SCHEMA["required"]

        for idx, flag in enumerate(flags):
            for req in required:
                if req not in flag:
                    errors.append(f"Record {idx}: Missing required field '{req}'")
            if "confidence" in flag and not (0.0 <= float(flag.get("confidence", 0)) <= 1.0):
                errors.append(f"Record {idx}: 'confidence' {flag.get('confidence')} out of bounds [0, 1]")
            if "pattern_type" in flag and flag["pattern_type"] not in SCREEN_4_SCHEMA["properties"]["pattern_type"]["enum"]:
                errors.append(f"Record {idx}: Invalid pattern_type '{flag['pattern_type']}' not in allowed enums")
            if "severity" in flag and flag["severity"] not in SCREEN_4_SCHEMA["properties"]["severity"]["enum"]:
                errors.append(f"Record {idx}: Invalid severity '{flag['severity']}' not in allowed enums")

        self.validation_results["screen_4_nft_flags"]["records_validated"] = len(flags)
        if errors:
            self.validation_results["screen_4_nft_flags"]["status"] = "FAILED"
            self.validation_results["screen_4_nft_flags"]["errors"] = errors[:10]
            return False
        else:
            self.validation_results["screen_4_nft_flags"]["status"] = "PASSED"
            return True

    def validate_screen_5_dataset(self) -> bool:
        """Validates production cashout matches against Screen 5 schema."""
        if not CASHOUT_PROD_JSON.exists():
            self.validation_results["screen_5_cashout_matches"]["errors"].append("cashout_matches_production.json not found")
            self.validation_results["screen_5_cashout_matches"]["status"] = "FAILED"
            return False

        with open(CASHOUT_PROD_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)

        matches = data.get("matches", [])
        errors = []
        required = SCREEN_5_SCHEMA["required"]

        for idx, match in enumerate(matches):
            for req in required:
                if req not in match:
                    errors.append(f"Record {idx}: Missing required field '{req}'")
            if "composite_match_score" in match and not (0.0 <= float(match.get("composite_match_score", 0)) <= 100.0):
                errors.append(f"Record {idx}: 'composite_match_score' {match.get('composite_match_score')} out of bounds [0, 100]")
            if "wallet_risk_tier" in match and match["wallet_risk_tier"] not in SCREEN_5_SCHEMA["properties"]["wallet_risk_tier"]["enum"]:
                errors.append(f"Record {idx}: Invalid wallet_risk_tier '{match['wallet_risk_tier']}' not in allowed enums")

        self.validation_results["screen_5_cashout_matches"]["records_validated"] = len(matches)
        if errors:
            self.validation_results["screen_5_cashout_matches"]["status"] = "FAILED"
            self.validation_results["screen_5_cashout_matches"]["errors"] = errors[:10]
            return False
        else:
            self.validation_results["screen_5_cashout_matches"]["status"] = "PASSED"
            return True

    def export_contract_spec(self):
        """Exports the complete OpenAPI/Data Contract Specification for Dashboard Integration."""
        contract_spec = {
            "info": {
                "title": "Risk Analytics Engine to Dashboard Integration API & Schema Contract Specification",
                "version": "1.0.0",
                "date_locked": "2026-11-10",
                "description": (
                    "Formal data schema contract between Risk Analytics Engine (Core Analytics) and Dashboard Integration "
                    "for integrating Screen 4 (Fake NFT Trades) and Screen 5 (P2P Cash-Out Match)."
                ),
                "authors": ["Analytics Lead", "Engineering Lead"],
                "intended_consumers": ["Dashboard Integration Lead", "Backend Integration Lead"]
            },
            "schemas": {
                "Screen4_NFTWashTradeFlag": SCREEN_4_SCHEMA,
                "Screen5_CashOutMatchEvent": SCREEN_5_SCHEMA
            },
            "endpoints_for_backend_team": [
                {
                    "route": "/api/v1/nft/wash-trades",
                    "method": "GET",
                    "target_screen": "Screen 4 (Fake NFT Trades)",
                    "parameters": [
                        {"name": "collection_id", "in": "query", "type": "string", "required": False},
                        {"name": "min_confidence", "in": "query", "type": "number", "default": 0.8},
                        {"name": "pattern_type", "in": "query", "type": "string", "required": False}
                    ],
                    "response_schema": "array of Screen4_NFTWashTradeFlag"
                },
                {
                    "route": "/api/v1/cashout/matches",
                    "method": "GET",
                    "target_screen": "Screen 5 (Cash-Out Match)",
                    "parameters": [
                        {"name": "wallet_address", "in": "query", "type": "string", "required": False},
                        {"name": "min_composite_score", "in": "query", "type": "number", "default": 30.0},
                        {"name": "correlation_tier", "in": "query", "type": "string", "required": False}
                    ],
                    "response_schema": "array of Screen5_CashOutMatchEvent"
                }
            ],
            "validation_audit": self.validation_results
        }

        with open(CONTRACT_SPEC_JSON, "w", encoding="utf-8") as f:
            json.dump(contract_spec, f, indent=2)
        print(f"[✓] Exported Dashboard Integration API contract specification to {CONTRACT_SPEC_JSON}")


def main():
    validator = DashboardContractValidator()
    print("[+] Validating Screen 4 dataset contract...")
    s4_ok = validator.validate_screen_4_dataset()
    print(f"    • Screen 4 Validation: {'PASSED' if s4_ok else 'FAILED'}")

    print("[+] Validating Screen 5 dataset contract...")
    s5_ok = validator.validate_screen_5_dataset()
    print(f"    • Screen 5 Validation: {'PASSED' if s5_ok else 'FAILED'}")

    validator.export_contract_spec()
    print("\n[★] Week 10 Dashboard Integration Data Contract Handshake Complete!")


if __name__ == "__main__":
    main()
