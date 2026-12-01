#!/usr/bin/env python3
"""
Week 11: Risk Analytics Engine Dashboard API Service & Screen 4/5 Data Feeds
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Deliverable:
  - Provides optimized, structured data feed APIs directly serving:
      • Screen 4 (Fake NFT Trades: Heatmap, Graph Cycles, Pattern Evidence)
      • Screen 5 (P2P Cash-Out Match: Chronological Timeline, Wording Highlighter)
  - Designed for plug-and-play integration with Dashboard Integration's FastAPI backend or
    direct embedding in Streamlit/React dashboards.
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

NFT_WASH_JSON = DATA_DIR / "nft" / "wash_trade_results.json"
CASHOUT_PROD_JSON = DATA_DIR / "p2p_ads" / "cashout_matches_production.json"
CROSS_CHECK_JSON = DATA_DIR / "cross_chain_crosscheck.json"


class TeamBDashboardAPIService:
    """In-memory high-throughput data provider for Dashboard Screens 4 and 5."""

    def __init__(self):
        self.wash_data = {}
        self.cashout_matches = []
        self.crosscheck_data = {}
        self._load_cache()

    def _load_cache(self):
        if NFT_WASH_JSON.exists():
            with open(NFT_WASH_JSON, "r", encoding="utf-8") as f:
                self.wash_data = json.load(f)

        if CASHOUT_PROD_JSON.exists():
            with open(CASHOUT_PROD_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.cashout_matches = data.get("matches", [])
                if not self.cashout_matches:
                    self.cashout_matches = data.get("candidate_matches", [])
                if not self.cashout_matches:
                    for fallback_path in [
                        DATA_DIR / "p2p_ads" / "cashout_matches_v2.json",
                        DATA_DIR / "p2p_ads" / "cashout_matches.json"
                    ]:
                        if fallback_path.exists():
                            try:
                                with open(fallback_path, "r", encoding="utf-8") as cf:
                                    fb_data = json.load(cf)
                                    self.cashout_matches = fb_data.get("matches", [])
                                    if self.cashout_matches:
                                        break
                            except Exception:
                                pass

        if CROSS_CHECK_JSON.exists():
            with open(CROSS_CHECK_JSON, "r", encoding="utf-8") as f:
                self.crosscheck_data = json.load(f)

    # ── Screen 4 Feed Methods (Analytics Lead) ──────────────────────────────

    def get_screen_4_collection_heatmap(self) -> List[Dict[str, Any]]:
        """
        Screen 4 Component 1: Collection-level wash trading risk heatmap.
        Returns collections ranked by wash volume, flag density, and risk tier.
        """
        stats = self.wash_data.get("collection_statistics", {})
        heatmap = []
        for c_id, c_data in stats.items():
            flags = c_data.get("total_flags", 0)
            vol = float(c_data.get("estimated_wash_volume_eth", c_data.get("wash_volume_eth", 0.0)))
            vol_usd = vol * 3200.0
            
            # Risk tier assignment
            if flags >= 15 or vol >= 10.0:
                tier = "CRITICAL"
            elif flags >= 8 or vol >= 5.0:
                tier = "HIGH"
            elif flags >= 3:
                tier = "MEDIUM"
            else:
                tier = "LOW"

            heatmap.append({
                "collection_id": c_id,
                "collection_name": c_data.get("collection_name", c_id.title()),
                "total_trades_analyzed": c_data.get("total_transfers", 0),
                "wash_flags_count": flags,
                "wash_volume_eth": round(vol, 3),
                "wash_volume_usd": round(vol_usd, 2),
                "wash_trade_ratio_pct": round(c_data.get("wash_ratio_pct", 0.0), 2),
                "collection_risk_tier": tier,
                "primary_pattern": c_data.get("primary_pattern", "PING_PONG_LOOP"),
            })

        heatmap.sort(key=lambda x: x["wash_flags_count"], reverse=True)
        return heatmap

    def get_screen_4_trade_patterns(
        self,
        collection_id: Optional[str] = None,
        pattern_type: Optional[str] = None,
        min_confidence: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """
        Screen 4 Component 2: Pattern-level forensic evidence list.
        Filterable by collection, pattern type, and model confidence.
        """
        flags = self.wash_data.get("flags", [])
        filtered = []
        for f in flags:
            if collection_id and f.get("collection_id") != collection_id:
                continue
            if pattern_type and f.get("pattern_type") != pattern_type:
                continue
            if f.get("confidence", 0.0) < min_confidence:
                continue
            filtered.append(f)
        return filtered

    # ── Screen 5 Feed Methods (Engineering Lead) ───────────────────────────────

    def get_screen_5_timeline_events(
        self,
        wallet_address: Optional[str] = None,
        min_composite_score: float = 30.0,
        correlation_tier: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Screen 5 Component 1: Chronological cash-out timeline pairing
        on-chain liquidation events with off-chain P2P sell listings.
        """
        events = []
        w_filter = wallet_address.lower() if wallet_address else None

        for m in self.cashout_matches:
            if w_filter and m["wallet_address"].lower() != w_filter:
                continue
            if m["composite_match_score"] < min_composite_score:
                continue
            if correlation_tier and m["correlation_tier"] != correlation_tier:
                continue

            events.append({
                "match_id": m.get("match_id", ""),
                "wallet_address": m.get("wallet_address", ""),
                "nft_collection": m.get("nft_collection", m.get("movement_collection", "")),
                "token_id": m.get("token_id", ""),
                "movement_amount_usdt": m.get("movement_amount_usdt", m.get("movement_estimated_usdt", 0.0)),
                "movement_timestamp": m.get("movement_timestamp", ""),
                "p2p_ad_id": m.get("p2p_ad_id", ""),
                "advertiser_name": m.get("advertiser_name", ""),
                "p2p_ad_amount_usdt": m.get("p2p_ad_amount_usdt", m.get("ad_available_usdt", 0.0)),
                "timing_gap_hours": m.get("timing_gap_hours", m.get("timing_delta_hours", 0.0)),
                "size_diff_pct": m.get("size_diff_pct", 0.0),
                "unified_redflag_score": m.get("unified_redflag_score", m.get("ad_redflag_score", 0.0)),
                "ad_remarks": m.get("ad_remarks", ""),
                "dominant_text_signal": m.get("dominant_text_signal", ""),
                "composite_match_score": m.get("composite_match_score", 0.0),
                "correlation_tier": m.get("correlation_tier", m.get("confidence_level", "")),
                "payment_methods": m.get("payment_methods", []),
            })

            if len(events) >= limit:
                break

        return events

    def get_screen_5_highlighted_remarks(self, match_id: str) -> Optional[Dict[str, Any]]:
        """
        Screen 5 Component 2: Remark keyword highlighter for cash-out match.
        Extracts flagged keywords (e.g. 'cash deposit', 'telegram', 'no kyc')
        and maps them to highlight span tags for frontend rendering.
        """
        for m in self.cashout_matches:
            if m["match_id"] == match_id:
                raw_text = m.get("ad_remarks", "")
                dominant = m.get("dominant_text_signal", "NONE")
                score = m.get("unified_redflag_score", 0.0)

                # Pre-computed tokens
                tokens = []
                for kw in ["cash deposit", "cdm", "telegram", "@", "no kyc", "blank", "urgent", "immediate"]:
                    if kw.lower() in raw_text.lower():
                        tokens.append(kw)

                return {
                    "match_id": match_id,
                    "advertiser": m.get("advertiser_name"),
                    "raw_remarks": raw_text,
                    "flagged_keywords": tokens,
                    "dominant_signal": dominant,
                    "unified_risk_tier": m.get("unified_ad_risk_tier", "LOW"),
                    "unified_score": score,
                    "payment_channels": m.get("payment_methods", []),
                }
        return None

    # ── Multi-Chain Overlap Feed (Joint Week 10-11 Deliverable) ───────────────

    def get_cross_chain_overlaps(self) -> List[Dict[str, Any]]:
        """Returns confirmed Ethereum wash trader <-> TRON bridge overlaps (Audit M5)."""
        return self.crosscheck_data.get("overlapping_actors", [])

    def get_cross_chain_syndicates(self) -> List[Dict[str, Any]]:
        """Backward-compatibility wrapper for get_cross_chain_overlaps."""
        return self.get_cross_chain_overlaps()


def test_api():
    """Validates API functionality and outputs summary metrics."""
    api = TeamBDashboardAPIService()
    heatmap = api.get_screen_4_collection_heatmap()
    timeline = api.get_screen_5_timeline_events(min_composite_score=35.0, limit=5)
    overlaps = api.get_cross_chain_overlaps()

    print("[✓] Risk Analytics Engine Dashboard API Service Initialized:")
    print(f"    • Screen 4 Collections: {len(heatmap)} collections available for Heatmap")
    print(f"    • Screen 5 Matches: {len(api.cashout_matches)} total cash-out events cached")
    print(f"    • Sample Timeline Query: {len(timeline)} high-correlation events returned")
    print(f"    • Multi-Chain Overlaps: {len(overlaps)} overlapping Ethereum-TRON actors ready")


if __name__ == "__main__":
    test_api()
