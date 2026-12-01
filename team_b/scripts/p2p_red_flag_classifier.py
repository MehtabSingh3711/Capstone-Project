#!/usr/bin/env python3
"""
P2P Advertisement Red-Flag Text Classifier
Cross-Chain Crypto Risk Analytics Platform

Performs multi-category risk classification and NLP feature extraction on P2P ad remarks,
evaluating compliance risks, KYC evasion, narration tampering, and illicit cash-out signals.
"""

import os
import sys
import json
import csv
import re
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "p2p_ads"
INPUT_CSV = DATA_DIR / "latest_collected_ads.csv"
OUTPUT_JSON = DATA_DIR / "red_flag_analysis.json"
OUTPUT_CSV = DATA_DIR / "red_flag_analysis.csv"

# Weighted Red-Flag Categories & Patterns
RISK_CATEGORIES = {
    "CASH_CDM_OFFLINE": {
        "weight": 35.0,
        "description": "Physical cash, CDM machine deposit, or face-to-face settlement bypassing banking AML controls",
        "patterns": [
            r"\bcash deposit\b",
            r"\bcdm machine\b",
            r"\bcdm\b",
            r"\bcash in hand\b",
            r"\bdirect cash\b",
            r"\bface to face\b",
            r"\bover[- ]the[- ]counter\b",
            r"\botc desk\b",
        ],
    },
    "OFF_PLATFORM_COMMS": {
        "weight": 25.0,
        "description": "Attempt to move communication outside exchange escrow monitoring (Telegram, Wickr, Signal)",
        "patterns": [
            r"\btelegram\b",
            r"\bwickr\b",
            r"\bsignal\b",
            r"@[a-zA-Z0-9_]+",
            r"\bconnect on\b",
            r"\bcontact on\b",
        ],
    },
    "NARRATION_TAMPERING": {
        "weight": 20.0,
        "description": "Explicit instructions to falsify bank transfer remarks or obscure cryptocurrency purpose",
        "patterns": [
            r"\bno crypto\b",
            r"\bno usdt\b",
            r"\bleave blank\b",
            r"\bremarks blank\b",
            r"\bkeep remarks blank\b",
            r"\bconsulting fees\b",
            r"\bloan repayment\b",
            r"\bfamily transfer\b",
            r"\bfood expense\b",
            r"\bservices rendered\b",
            r"\bpersonal transfer\b",
            r"\bcompletely empty\b",
        ],
    },
    "THIRD_PARTY_ACCOUNTS": {
        "weight": 20.0,
        "description": "Acceptance or solicitation of third-party bank payments, facilitating mule account networks",
        "patterns": [
            r"\bthird[- ]party\b",
            r"\bthird party payment\b",
            r"\bcorporate accounts available\b",
            r"\bmultiple corporate\b",
            r"\bconsent slip\b",
        ],
    },
    "KYC_EVASION_DISGUISE": {
        "weight": 15.0,
        "description": "Circumventing PAN limits or KYC verification controls",
        "patterns": [
            r"\bno kyc\b",
            r"\bno pan limit\b",
            r"\bno bank transfer trace\b",
            r"\bno lien guaranteed\b",
            r"\bclean white funds\b",
            r"\bwithout kyc\b",
        ],
    },
    "URGENCY_PRESSURE": {
        "weight": 10.0,
        "description": "High-velocity urgency tactics typical of rapid cash-out phases",
        "patterns": [
            r"\burgent\b",
            r"\bimmediate cash out\b",
            r"\bwithin 5 mins\b",
            r"\bin 2 minutes\b",
            r"\b60 seconds\b",
            r"\binstant release\b",
            r"\bfast release\b",
        ],
    },
}


class P2PRedFlagClassifier:
    """Classifies P2P ad remarks into risk tiers and extracts forensic evidence."""

    def __init__(self, data_path: Path = INPUT_CSV):
        self.data_path = data_path
        self.ads_df = pd.DataFrame()
        self.tfidf_vectorizer = None
        self.tfidf_feature_names = []

    def load_data(self) -> pd.DataFrame:
        if not self.data_path.exists():
            raise FileNotFoundError(f"Input file not found: {self.data_path}")
        self.ads_df = pd.read_csv(self.data_path)
        return self.ads_df

    def extract_category_matches(self, text: str) -> dict:
        """Evaluates regex patterns for each category and calculates raw category scores."""
        matched_categories = {}
        total_category_score = 0.0
        evidence_tokens = []

        text_lower = str(text).lower()

        for cat_name, cat_info in RISK_CATEGORIES.items():
            cat_matches = []
            for pattern in cat_info["patterns"]:
                hits = re.findall(pattern, text_lower)
                if hits:
                    cat_matches.extend(hits)

            if cat_matches:
                unique_hits = sorted(list(set(cat_matches)))
                score_contribution = cat_info["weight"] * min(len(unique_hits), 2) / 2.0
                total_category_score += score_contribution
                matched_categories[cat_name] = {
                    "weight": cat_info["weight"],
                    "description": cat_info["description"],
                    "matched_tokens": unique_hits,
                    "score_contribution": round(score_contribution, 2),
                }
                evidence_tokens.extend(unique_hits)

        # Baseline payment method risk multiplier
        return {
            "categories": matched_categories,
            "raw_score": total_category_score,
            "evidence_tokens": sorted(list(set(evidence_tokens))),
        }

    def compute_risk_profile(self, row: pd.Series, median_price: float = 90.0) -> dict:
        remarks = str(row.get("ad_remarks", "")).strip()
        is_placeholder = remarks.lower() in {"standard trade. no remarks specified.", "", "nan", "none"}
        payment_methods = str(row.get("payment_methods", "")).lower()
        price = float(row.get("price_per_unit", median_price))
        comp_rate = float(row.get("completion_rate_pct", 100.0))

        cat_results = self.extract_category_matches(remarks) if not is_placeholder else {"categories": {}, "raw_score": 0.0, "evidence_tokens": []}
        score = cat_results["raw_score"]

        # Additional risk signals:
        # Cash/CDM payment method multiplier
        if "cash" in payment_methods or "cdm" in payment_methods:
            score += 15.0

        # Dynamic off-market price premium relative to current market median (Fix B7)
        price_ratio = price / median_price if median_price > 0 else 1.0
        price_premium_flagged = False
        if price_ratio >= 1.04:  # >= 4% above median
            score += 15.0
            price_premium_flagged = True
        elif price_ratio >= 1.02:  # >= 2% above median
            score += 8.0
            price_premium_flagged = True

        # Sub-90% completion rate merchant handling high volume
        if comp_rate < 90.0:
            score += 10.0

        # Clamp score between 0 and 100
        final_score = min(max(score, 0.0), 100.0)

        # Assign risk tier
        if final_score >= 70.0:
            tier = "CRITICAL"
        elif final_score >= 45.0:
            tier = "HIGH"
        elif final_score >= 20.0:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        # Generate human-readable analyst justification
        reasons = []
        if is_placeholder:
            reasons.append("No ad remarks text specified")
        if "CASH_CDM_OFFLINE" in cat_results["categories"]:
            reasons.append("Physical cash/CDM machine deposit used to bypass banking trace")
        if "OFF_PLATFORM_COMMS" in cat_results["categories"]:
            reasons.append("Attempts to move chat to external messaging apps (Telegram/Signal/Wickr)")
        if "NARRATION_TAMPERING" in cat_results["categories"]:
            reasons.append("Direct request to conceal crypto nature in bank transfer remarks")
        if "THIRD_PARTY_ACCOUNTS" in cat_results["categories"]:
            reasons.append("Facilitates third-party payments or mule corporate accounts")
        if "KYC_EVASION_DISGUISE" in cat_results["categories"]:
            reasons.append("Explicit evasion of PAN/KYC limits or AML freezes")
        if price_premium_flagged:
            reasons.append(f"Significant price premium (₹{price:.2f}/USDT, +{((price_ratio-1)*100):.1f}% above median ₹{median_price:.2f})")

        if not reasons:
            reasons.append("Standard market P2P ad with typical rates and bank transfers")

        # Pseudonymize advertiser name for privacy (Fix S8)
        raw_adv = str(row.get("advertiser_name", "Anonymous"))
        if len(raw_adv) > 6:
            masked_adv = raw_adv[:3] + "***" + raw_adv[-2:]
        else:
            masked_adv = raw_adv[:2] + "***" if len(raw_adv) > 2 else "Merchant"

        return {
            "ad_id": row.get("ad_id"),
            "platform": row.get("platform"),
            "advertiser_name": masked_adv,
            "asset": row.get("asset"),
            "fiat": row.get("fiat_currency"),
            "price_inr": price,
            "market_median_inr": round(median_price, 2),
            "available_usdt": float(row.get("available_amount", 0.0)),
            "payment_methods": row.get("payment_methods"),
            "completion_rate_pct": comp_rate,
            "ad_timestamp": row.get("ad_timestamp"),
            "ad_remarks": remarks if not is_placeholder else "None",
            "has_remarks_text": not is_placeholder,
            "risk_score": round(final_score, 2),
            "risk_tier": tier,
            "flagged_categories": list(cat_results["categories"].keys()),
            "evidence_tokens": cat_results["evidence_tokens"],
            "analyst_justification": "; ".join(reasons),
        }

    def train_tfidf_features(self):
        """Extracts top TF-IDF keywords while preserving critical negation terms (Fix B14)."""
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
        custom_stopwords = list(ENGLISH_STOP_WORDS - {"no", "not", "without", "never", "none", "cannot"})

        remarks_list = [
            str(r) for r in self.ads_df["ad_remarks"].fillna("")
            if str(r).lower() not in {"standard trade. no remarks specified.", "", "nan", "none"}
        ]
        if not remarks_list:
            remarks_list = ["standard trade bank transfer upi", "instant payment fast release"]

        self.tfidf_vectorizer = TfidfVectorizer(
            stop_words=custom_stopwords,
            ngram_range=(1, 2),
            max_features=25,
            lowercase=True,
        )
        self.tfidf_vectorizer.fit(remarks_list)
        self.tfidf_feature_names = self.tfidf_vectorizer.get_feature_names_out().tolist()

    def run(self) -> dict:
        print("=" * 75)
        print("Fake NFT Trades & Cash-Out Analytics — P2P Red-Flag Text Classifier")
        print("=" * 75)

        self.load_data()
        print(f"[+] Loaded {len(self.ads_df)} ads from {self.data_path.name}")

        self.train_tfidf_features()
        print(f"[+] Extracted top NLP TF-IDF vocabulary features: {len(self.tfidf_feature_names)} terms")

        results = []
        tier_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        category_distribution = {cat: 0 for cat in RISK_CATEGORIES}

        for _, row in self.ads_df.iterrows():
            profile = self.compute_risk_profile(row)
            results.append(profile)
            tier_counts[profile["risk_tier"]] += 1
            for c in profile["flagged_categories"]:
                category_distribution[c] += 1

        # Summary metadata
        output_payload = {
            "metadata": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "analysts": ["Analytics Lead", "Engineering Lead"],
                "team": "Risk Analytics Engine (Fake NFT Trades + Cash-Out Matching)",
                "total_ads_analyzed": len(results),
                "risk_tier_breakdown": tier_counts,
                "category_frequency": category_distribution,
                "top_tfidf_features": self.tfidf_feature_names,
            },
            "classified_ads": results,
        }

        # Export JSON
        with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
            json.dump(output_payload, f, indent=2)
        print(f"[+] Exported structured analysis to {OUTPUT_JSON}")

        # Export CSV
        results_df = pd.DataFrame(results)
        results_df["flagged_categories"] = results_df["flagged_categories"].apply(lambda x: ";".join(x))
        results_df["evidence_tokens"] = results_df["evidence_tokens"].apply(lambda x: ";".join(x))
        results_df.to_csv(OUTPUT_CSV, index=False)
        print(f"[+] Exported flat analysis table to {OUTPUT_CSV}")

        # Console Summary
        print("\n" + "=" * 75)
        print("CLASSIFICATION SUMMARY")
        print("=" * 75)
        print(f"  Total Ads Analyzed: {len(results)}")
        print(f"  CRITICAL Risk:      {tier_counts['CRITICAL']} ({tier_counts['CRITICAL']/len(results)*100:.1f}%)")
        print(f"  HIGH Risk:          {tier_counts['HIGH']} ({tier_counts['HIGH']/len(results)*100:.1f}%)")
        print(f"  MEDIUM Risk:        {tier_counts['MEDIUM']} ({tier_counts['MEDIUM']/len(results)*100:.1f}%)")
        print(f"  LOW Risk (Safe):    {tier_counts['LOW']} ({tier_counts['LOW']/len(results)*100:.1f}%)")
        print("\n  Top Red-Flag Categories Detected:")
        for cat, cnt in sorted(category_distribution.items(), key=lambda x: x[1], reverse=True):
            print(f"    - {cat:<25}: {cnt} ads")

        print("\n  Sample High-Risk Ad Detected:")
        crit_samples = [r for r in results if r["risk_tier"] == "CRITICAL"]
        if crit_samples:
            s = crit_samples[0]
            print(f"    ID: {s['ad_id']} | Merchant: {s['advertiser_name']} | Price: ₹{s['price_inr']}")
            print(f"    Score: {s['risk_score']} ({s['risk_tier']})")
            print(f"    Remarks: \"{s['ad_remarks']}\"")
            print(f"    Justification: {s['analyst_justification']}")

        print("\n[✓] P2P Red-Flag text classification complete.")
        return output_payload


def main():
    classifier = P2PRedFlagClassifier()
    classifier.run()


if __name__ == "__main__":
    main()
