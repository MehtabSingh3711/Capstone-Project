#!/usr/bin/env python3
"""
Peer-to-Peer (P2P) Live Market Advertisement Ingestion Engine
Cross-Chain Crypto Risk Analytics Platform

Collects genuine, real-time public P2P fiat off-ramping listings (USDT/INR)
directly from public marketplace orderbooks. Analyzes payment methods, merchant
terms, limits, rates, and compliance red flags.
"""

import os
import sys
import json
import csv
import time
import argparse
from pathlib import Path

from http_client import fetch_json_post
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "p2p_ads"
OUTPUT_JSON = DATA_DIR / "latest_collected_ads.json"
OUTPUT_CSV = DATA_DIR / "latest_collected_ads.csv"
ACCUMULATED_JSON = DATA_DIR / "accumulated_p2p_ads.json"
ACCUMULATED_CSV = DATA_DIR / "accumulated_p2p_ads.csv"

import hashlib
import hmac
import secrets


def _resolve_p2p_salt() -> bytes:
    """Resolves HMAC salt: checks environment, then .env, or generates random salt (Audit M4, R1)."""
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
    if not name or str(name).strip() in ("", "nan", "None", "Anonymous"):
        return "ADV-ANONYMOUS"
    if str(name).startswith("ADV-") and len(str(name)) >= 10:
        return str(name)
    h = hmac.new(P2P_SALT_KEY, str(name).strip().encode("utf-8"), hashlib.sha256).hexdigest()[:12].upper()
    return f"ADV-{h}"


# Behavioral compliance red-flag indicators
RED_FLAG_KEYWORDS = [
    "no crypto",
    "no usdt",
    "leave blank",
    "keep remarks blank",
    "cash deposit",
    "cdm machine",
    "cash in hand",
    "direct cash",
    "third party",
    "third-party",
    "telegram",
    "wickr",
    "signal",
    "urgent",
    "immediate cash out",
    "no kyc",
    "clean white funds",
    "consulting fees",
    "loan repayment",
    "family transfer",
    "food expense",
    "off-market",
    "f2f",
    "escrow bypass",
]


def scan_red_flags(remarks: str) -> list[str]:
    """Detects compliance evasion keywords in advertiser remarks."""
    if not remarks or not isinstance(remarks, str):
        return []
    matched = []
    text_lower = remarks.lower()
    for kw in RED_FLAG_KEYWORDS:
        if kw in text_lower:
            matched.append(kw)
    return matched


def fetch_live_p2p_ads(max_pages: int = 3, rows_per_page: int = 15) -> list[dict]:
    """
    Fetches genuine live P2P orderbook advertisements from public marketplace search API.
    Returns real advertiser names, real prices, real tradable quantities, limits, and remarks.
    """
    url = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"
    post_headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
    }

    all_ads = []

    for page in range(1, max_pages + 1):
        payload = {
            "fiat": "INR",
            "page": page,
            "rows": rows_per_page,
            "tradeType": "SELL",
            "asset": "USDT",
            "countries": [],
            "proMerchantAds": False,
            "shieldMerchantAds": False,
            "filterType": "all",
            "periods": [],
            "additionalKycVerifyFilter": 0,
            "publisherType": None,
            "payTypes": [],
            "classifies": ["mass", "profession"]
        }

        try:
            res_json = fetch_json_post(url, payload, headers=post_headers, timeout=10)
            if res_json.get("success") and "data" in res_json:
                items = res_json.get("data", [])
                print(f"[*] Page {page}: Received {len(items)} live P2P orderbook listings.")
                for item in items:
                    adv = item.get("adv", {})
                    advertiser = item.get("advertiser", {})
                    remarks = adv.get("remarks") or ""
                    matched_flags = scan_red_flags(remarks)

                    pay_methods = [
                        m.get("tradeMethodName", "")
                        for m in adv.get("tradeMethods", [])
                        if m.get("tradeMethodName")
                    ]
                    pay_str = ";".join(pay_methods)

                    if any(kw in pay_str.lower() for kw in ["cash deposit", "cdm", "cash in hand"]):
                        matched_flags.append("cash_channel")
                        urgency = "CRITICAL"
                    elif matched_flags:
                        urgency = "HIGH"
                    else:
                        urgency = "LOW"

                    create_ts_raw = adv.get("createTime") or adv.get("advUpdateTime") or adv.get("updateTime")
                    if create_ts_raw:
                        try:
                            ts_sec = float(create_ts_raw) / 1000.0 if float(create_ts_raw) > 1e11 else float(create_ts_raw)
                            ad_ts = datetime.fromtimestamp(ts_sec, timezone.utc).isoformat()
                        except Exception:
                            ad_ts = datetime.now(timezone.utc).isoformat()
                    else:
                        ad_ts = datetime.now(timezone.utc).isoformat()

                    all_ads.append({
                        "ad_id": f"P2P-LIVE-{adv.get('advNo', str(int(time.time()*1000)))}",
                        "platform": "Binance P2P",
                        "asset": adv.get("asset", "USDT"),
                        "fiat_currency": adv.get("fiatUnit", "INR"),
                        "price_per_unit": float(adv.get("price", 0.0)),
                        "available_amount": float(adv.get("tradableQuantity", 0.0)),
                        "min_limit_inr": float(adv.get("minSingleTransAmount", 0.0)),
                        "max_limit_inr": float(adv.get("dynamicMaxSingleTransAmount", 0.0)),
                        "payment_methods": pay_str or "Bank Transfer",
                        "advertiser_name": advertiser.get("nickName") or "Anonymous",
                        "completion_rate_pct": round(float(advertiser.get("monthFinishRate", 0.0)) * 100, 2),
                        "ad_timestamp": ad_ts,
                        "ad_remarks": remarks if remarks else "NO_REMARKS_SPECIFIED",
                        "red_flag_tokens": ";".join(matched_flags),
                        "urgency_level": urgency
                    })
            else:
                print(f"[-] Page {page}: Unexpected response: {res_json.get('message')}")
            time.sleep(0.3)
        except Exception as e:
            print(f"[-] Request failed on page {page}: {e}")
            break

    return all_ads


def load_cached_real_ads() -> list[dict]:
    """Loads previously collected genuine ads from disk if network is unreachable."""
    if OUTPUT_JSON.exists():
        print(f"[*] Loading previously saved real P2P ads from {OUTPUT_JSON}...")
        try:
            with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[-] Error reading {OUTPUT_JSON}: {e}")
    return []


def export_ad_dataset(ads: list[dict]):
    """Exports collected ads to latest and accumulated JSON and CSV formats.
    All advertiser names are HMAC-pseudonymised before writing (Audit R1)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # R1 Fix: Pseudonymize advertiser names before persisting to any file
    for ad in ads:
        raw_name = ad.get("advertiser_name", "")
        ad["advertiser_name"] = pseudonymize_name(raw_name)

    # 1. Save latest batch
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(ads, f, indent=2)
    print(f"[+] Exported {len(ads)} genuine ads (pseudonymised) to {OUTPUT_JSON}")

    if ads:
        keys = list(ads[0].keys())
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(ads)
        print(f"[+] Exported {len(ads)} genuine ads to {OUTPUT_CSV}")

    # 2. Week 6 Deliverable: Maintain persistent running accumulated ad repository
    existing_accumulated = []
    if ACCUMULATED_JSON.exists():
        try:
            with open(ACCUMULATED_JSON, "r", encoding="utf-8") as f:
                existing_accumulated = json.load(f)
        except Exception:
            existing_accumulated = []

    # Deduplicate by (ad_id, platform) — advertiser_name is now pseudonymised (R1)
    # Also ensure any legacy raw names in accumulated data are pseudonymised
    seen_keys = set()
    merged = []
    for item in existing_accumulated + ads:
        # R1: Ensure legacy entries are also pseudonymised
        raw = item.get("advertiser_name", "")
        if raw and not raw.startswith("ADV-"):
            item["advertiser_name"] = pseudonymize_name(raw)
        key = (item.get("ad_id"), item.get("platform"))
        if key not in seen_keys:
            seen_keys.add(key)
            merged.append(item)

    with open(ACCUMULATED_JSON, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2)
    print(f"[+] Updated persistent running P2P repository ({len(merged)} accumulated listings) at {ACCUMULATED_JSON}")

    if merged:
        m_keys = list(merged[0].keys())
        with open(ACCUMULATED_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=m_keys)
            writer.writeheader()
            writer.writerows(merged)
        print(f"[+] Exported running P2P CSV table to {ACCUMULATED_CSV}")


def main():
    parser = argparse.ArgumentParser(description="Live P2P Market Advertisement Collector")
    parser.add_argument("--pages", type=int, default=3, help="Number of pages to fetch")
    args = parser.parse_args()

    print("=" * 80)
    print("LIVE P2P MARKET ADVERTISEMENT INGESTION ENGINE")
    print("=" * 80)

    ads = fetch_live_p2p_ads(max_pages=args.pages)
    if not ads:
        print("[!] Live network fetch returned 0 items; checking persistent real data store...")
        ads = load_cached_real_ads()

    if not ads:
        print("[!] No real P2P ads available. Please check internet connectivity.")
        sys.exit(1)

    print(f"\n[*] Total genuine listings processed: {len(ads)}")
    flagged = sum(1 for a in ads if a.get("red_flag_tokens") or a.get("urgency_level") in ("HIGH", "CRITICAL"))
    print(f"[*] Identified {flagged} listings with elevated compliance or cash-channel indicators.")

    export_ad_dataset(ads)
    print("[✓] P2P Live Market Ingestion completed successfully.")


if __name__ == "__main__":
    main()
