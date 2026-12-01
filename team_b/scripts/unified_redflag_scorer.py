#!/usr/bin/env python3
"""
Week 7: Unified Red-Flag Scorer (ML + Rule-Based Fusion)
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Fuses two independent compliance analytical engines:
  1. Supervised NLP Classifier (TF-IDF + Logistic Regression, weights loaded from safe JSON)
  2. Rule-Based Pattern Matcher (Regex heuristics + payment channels + dynamic price deviations)

Remediations implemented:
  - Eliminates insecure pickle loading via safe JSON model weights (Audit S1)
  - Distinguishes absent remarks as NO_REMARKS_SPECIFIED without false positive inflation (Audit B6)
  - Compares prices dynamically against market median (Audit B7)
  - Pseudonymizes advertiser names for privacy and compliance (Audit S3, S8)
"""

import sys
import json
import re
import math
import hashlib
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "p2p_ads"

# Inputs
INPUT_CSV = DATA_DIR / "latest_collected_ads.csv"
ACCUMULATED_CSV = DATA_DIR / "accumulated_p2p_ads.csv"
MODEL_JSON = DATA_DIR / "p2p_classifier_model.json"
REDFLAG_ANALYSIS_JSON = DATA_DIR / "red_flag_analysis.json"

# Output
OUTPUT_JSON = DATA_DIR / "unified_redflag_scores.json"
OUTPUT_CSV = DATA_DIR / "unified_redflag_scores.csv"

# Rule-based categories and regex patterns
RISK_CATEGORIES = {
    "CASH_CDM_OFFLINE": {
        "weight": 25.0,
        "patterns": [
            r"\bcdm\b", r"\bcash deposit\b", r"\bf2f\b", r"\bface to face\b",
            r"\bin hand cash\b", r"\bphysical cash\b", r"\boffline cash\b",
            r"\bcash kiosk\b", r"\bcash meetup\b", r"\bpaper cash\b",
        ],
    },
    "OFF_PLATFORM_COMM": {
        "weight": 20.0,
        "patterns": [
            r"\btelegram\b", r"\bwickr\b", r"\bsignal\b",
            r"@[a-zA-Z0-9_]+", r"\bconnect on\b", r"\bcontact on\b",
        ],
    },
    "NARRATION_TAMPERING": {
        "weight": 20.0,
        "patterns": [
            r"\bno crypto\b", r"\bno usdt\b", r"\bleave blank\b",
            r"\bremarks blank\b", r"\bkeep remarks blank\b",
            r"\bconsulting fees\b", r"\bloan repayment\b",
            r"\bfamily transfer\b", r"\bfood expense\b",
            r"\bservices rendered\b", r"\bpersonal transfer\b",
        ],
    },
    "THIRD_PARTY_ACCOUNTS": {
        "weight": 20.0,
        "patterns": [
            r"\bthird[- ]party\b", r"\bthird party payment\b",
            r"\bcorporate accounts available\b", r"\bmultiple corporate\b",
            r"\bconsent slip\b",
        ],
    },
    "KYC_EVASION_DISGUISE": {
        "weight": 15.0,
        "patterns": [
            r"\bno kyc\b", r"\bno pan limit\b", r"\bno bank transfer trace\b",
            r"\bno lien guaranteed\b", r"\bclean white funds\b", r"\bwithout kyc\b",
        ],
    },
    "URGENCY_PRESSURE": {
        "weight": 10.0,
        "patterns": [
            r"\burgent\b", r"\bimmediate cash out\b", r"\bwithin 5 mins\b",
            r"\bin 2 minutes\b", r"\b60 seconds\b", r"\binstant release\b",
            r"\bfast release\b",
        ],
    },
}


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


def compute_rule_based_score(text: str, payment_methods: str = "", price: float = 90.0, median_price: float = 90.0) -> tuple[float, list[str]]:
    """Calculates rule-based score against patterns and dynamic price deviations (Audit B7)."""
    text_lower = str(text).lower()
    pay_lower = str(payment_methods).lower()
    score = 0.0
    matched = []

    # Ignore placeholder text
    if "no remarks specified" not in text_lower and text_lower != "nan":
        for cat_name, cat_info in RISK_CATEGORIES.items():
            cat_hits = []
            for pattern in cat_info["patterns"]:
                if re.search(pattern, text_lower):
                    cat_hits.append(pattern)
            if cat_hits:
                contribution = cat_info["weight"] * min(len(cat_hits), 2) / 2.0
                score += contribution
                matched.append(cat_name)

    # Payment method bonus
    if "cash" in pay_lower or "cdm" in pay_lower:
        score += 15.0
        matched.append("CASH_PAYMENT_CHANNEL")

    # Dynamic off-market price premium (Audit B7)
    if median_price > 0:
        if price >= median_price * 1.05:
            score += 15.0
            matched.append("HIGH_PRICE_PREMIUM")
        elif price >= median_price * 1.025:
            score += 10.0
            matched.append("MODERATE_PRICE_PREMIUM")

    return min(score, 100.0), matched


def load_json_model() -> dict:
    """Loads the trained ML classifier pipeline from safe JSON (Audit S1)."""
    if not MODEL_JSON.exists():
        print(f"[!] Safe JSON model not found at {MODEL_JSON}. Running in rule-based mode.")
        return None
    with open(MODEL_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def compute_ml_probability_from_json(model: dict, text: str) -> float:
    """Computes exact inference probability from JSON model weights via pure vector math (Audit S1)."""
    if not model or not text:
        return 0.0
    text_clean = str(text).strip()
    if not text_clean or "no remarks specified" in text_clean.lower() or text_clean.lower() == "nan":
        return 0.0

    words = re.findall(r"\b\w\w+\b", text_clean.lower())
    tokens = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]} {words[i+1]}")

    vocab = model.get("vocabulary", {})
    idf = model.get("idf", [])
    coef = model.get("coef", [])
    intercept = model.get("intercept", 0.0)

    counts = {}
    for tok in tokens:
        if tok in vocab:
            counts[tok] = counts.get(tok, 0) + 1

    if not counts:
        return 0.0

    tf_idf = {}
    sum_sq = 0.0
    for tok, c in counts.items():
        idx = vocab[tok]
        val = (1.0 + math.log(c)) * idf[idx]
        tf_idf[idx] = val
        sum_sq += val * val

    norm = math.sqrt(sum_sq) if sum_sq > 0 else 1.0
    z = intercept
    for idx, val in tf_idf.items():
        z += (val / norm) * coef[idx]

    prob = 1.0 / (1.0 + math.exp(-max(min(z, 20.0), -20.0)))
    return float(prob)


def compute_unified_score(ml_prob: float, rule_score: float, has_text: bool,
                          ml_weight: float = 0.55, rule_weight: float = 0.45) -> float:
    """
    Fuses ML probability and rule-based score into a single unified score [0-100].
    If no text remarks are provided, scores rely on rule-based structural channels (Audit B6).
    """
    if not has_text:
        return min(round(rule_score, 2), 100.0)

    ml_scaled = ml_prob * 100.0
    fused = (ml_weight * ml_scaled) + (rule_weight * rule_score)
    return min(round(fused, 2), 100.0)


def assign_unified_tier(score: float) -> str:
    """Assigns risk tier based on unified score."""
    if score >= 70.0:
        return "CRITICAL"
    elif score >= 45.0:
        return "HIGH"
    elif score >= 20.0:
        return "MEDIUM"
    else:
        return "LOW"


def run():
    print("=" * 80)
    print("WEEK 7: UNIFIED RED-FLAG SCORER (SAFE JSON ML + DYNAMIC RULES)")
    print("Fake NFT Trades & Cash-Out Analytics")
    print("Capstone: Cross-Chain Crypto Risk Analytics Dashboard")
    print("=" * 80)

    model = load_json_model()
    if model is not None:
        print(f"[+] Loaded safe JSON ML model weights ({len(model.get('vocabulary', {}))} features)")
    else:
        print("[!] ML model weights unavailable — running pure rule-based evaluation")

    input_path = ACCUMULATED_CSV if ACCUMULATED_CSV.exists() else INPUT_CSV
    if not input_path.exists():
        print(f"[!] No P2P ad data found at {input_path}")
        sys.exit(1)

    ads_df = pd.read_csv(input_path)
    print(f"[+] Loaded {len(ads_df)} P2P advertisements from {input_path.name}")

    # Compute dynamic price median across market snapshot (Audit B7)
    valid_prices = ads_df["price_per_unit"].dropna().astype(float)
    median_price = float(valid_prices.median()) if not valid_prices.empty else 90.0
    print(f"    • Market median price: ₹{median_price:.2f}/USDT")

    results = []
    tier_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}

    for _, row in ads_df.iterrows():
        ad_id = str(row.get("ad_id", ""))
        raw_remarks = str(row.get("ad_remarks", "")).strip()
        payment = str(row.get("payment_methods", ""))
        price = float(row.get("price_per_unit", median_price))
        available = float(row.get("available_amount", 0.0))

        has_genuine_text = bool(
            raw_remarks and 
            raw_remarks.lower() != "nan" and 
            "no remarks specified" not in raw_remarks.lower()
        )
        display_remarks = raw_remarks if has_genuine_text else "NO_REMARKS_SPECIFIED"

        # 1. ML probability
        ml_prob = compute_ml_probability_from_json(model, raw_remarks) if has_genuine_text else 0.0

        # 2. Rule-based score with dynamic price median
        rule_score, matched_cats = compute_rule_based_score(
            display_remarks, payment, price, median_price=median_price
        )

        # 3. Fused unified score
        unified = compute_unified_score(ml_prob, rule_score, has_text=has_genuine_text)
        tier = assign_unified_tier(unified)
        tier_counts[tier] += 1

        # Determine dominant signal
        if not has_genuine_text:
            dominant_signal = "PAYMENT_AND_PRICE_ONLY" if rule_score > 0 else "BASELINE_COMPLIANT"
        else:
            ml_component = ml_prob * 100.0 * 0.55
            rule_component = rule_score * 0.45
            dominant_signal = "ML_CLASSIFIER" if ml_component >= rule_component else "RULE_BASED"

        # Pseudonymize advertiser name (Audit S3, S8)
        adv_anon = pseudonymize_name(row.get("advertiser_name", ""))

        results.append({
            "ad_id": ad_id,
            "advertiser_name": adv_anon,
            "platform": row.get("platform", "Binance P2P"),
            "price_inr": price,
            "available_usdt": available,
            "payment_methods": payment,
            "ad_remarks": display_remarks,
            "has_genuine_text": has_genuine_text,
            "ml_classifier_probability": round(ml_prob, 4),
            "ml_classifier_score_component": round(ml_prob * 55.0, 2) if has_genuine_text else 0.0,
            "rule_based_raw_score": round(rule_score, 2),
            "rule_based_score_component": round(rule_score * 0.45, 2) if has_genuine_text else round(rule_score, 2),
            "unified_redflag_score": unified,
            "unified_risk_tier": tier,
            "dominant_signal": dominant_signal,
            "matched_rule_categories": ";".join(matched_cats),
            "ad_timestamp": str(row.get("ad_timestamp", "")),
        })

    output = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "analysts": ["Analytics Lead", "Engineering Lead"],
            "team": "Risk Analytics Engine (Fake NFT Trades + Cash-Out Matching)",
            "milestone": "Week 7 — Unified Red-Flag Scorer (Safe JSON ML + Dynamic Rules)",
            "fusion_weights": {"ml_classifier": 0.55, "rule_based": 0.45},
            "market_median_price_inr": round(median_price, 2),
            "total_ads_scored": len(results),
            "tier_breakdown": tier_counts,
            "ml_model_loaded": model is not None,
        },
        "scored_ads": results,
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"[+] Exported unified scores to {OUTPUT_JSON}")
    print(f"    • Tier Breakdown: {tier_counts}")

    # Export flat CSV with HMAC pseudonymized advertiser handles (Audit R1)
    results_df = pd.DataFrame(results)
    results_df.to_csv(OUTPUT_CSV, index=False)
    print(f"[+] Exported pseudonymized unified scores CSV to {OUTPUT_CSV}")


if __name__ == "__main__":
    run()
