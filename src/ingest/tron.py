"""Download and cache TronGrid account transaction history."""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

import requests

from src.config import RAW_DATA_DIR, get_api_key

BASE_URL = "https://api.trongrid.io"
PAGE_SIZE = 200
MAX_ATTEMPTS = 5
TIMEOUT_SECONDS = 30


def _cache_path(wallet: str, cache_dir: Path) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", wallet):
        raise ValueError("wallet must contain only letters, digits, underscores, or hyphens")
    return cache_dir / f"{wallet}.json"


def _get_page(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    for attempt in range(MAX_ATTEMPTS):
        response = session.get(url, params=params, headers=headers, timeout=TIMEOUT_SECONDS)
        if response.status_code in {403, 429} or response.status_code >= 500:
            if attempt == MAX_ATTEMPTS - 1:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
            time.sleep(delay)
            continue
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, dict) or not isinstance(page.get("data"), list):
            raise ValueError("TronGrid response must contain a data list")
        if not isinstance(page.get("meta"), dict):
            raise ValueError("TronGrid response must contain pagination metadata")
        if "success" in page and page["success"] is not True:
            raise ValueError("TronGrid reported an unsuccessful response")
        return page
    raise RuntimeError("TronGrid request exhausted retries")


def _collect_pages(
    session: requests.Session,
    wallet: str,
    endpoint: str,
    headers: dict[str, str],
) -> list[dict[str, Any]]:
    url = f"{BASE_URL}/v1/accounts/{wallet}/transactions{endpoint}"
    params: dict[str, Any] = {"limit": PAGE_SIZE, "only_confirmed": "true"}
    pages = []
    seen_fingerprints = set()
    while True:
        page = _get_page(session, url, params, headers)
        pages.append(page)
        fingerprint = page.get("meta", {}).get("fingerprint")
        if not fingerprint:
            break
        if not isinstance(fingerprint, str):
            raise ValueError("TronGrid pagination fingerprint must be a string")
        if fingerprint in seen_fingerprints:
            raise ValueError("TronGrid repeated a pagination fingerprint")
        seen_fingerprints.add(fingerprint)
        params["fingerprint"] = fingerprint
    return pages


def ingest_wallet(
    wallet: str,
    *,
    cache_dir: Path | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Fetch native and TRC-20 history once, caching all raw pages per wallet."""
    directory = Path(cache_dir) if cache_dir is not None else RAW_DATA_DIR / "tron"
    path = _cache_path(wallet, directory)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    client = session or requests.Session()
    headers = {}
    api_key = get_api_key("TRONGRID_API_KEY")
    if api_key:
        headers["TRON-PRO-API-KEY"] = api_key
    result = {
        "wallet": wallet,
        "chain": "tron",
        "transactions": _collect_pages(client, wallet, "", headers),
        "trc20_transactions": _collect_pages(client, wallet, "/trc20", headers),
    }
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as temp:
        temp_path = Path(temp.name)
        json.dump(result, temp, ensure_ascii=False)
    os.replace(temp_path, path)
    return result


def ingest_wallets(
    wallets: list[str], *, session: requests.Session | None = None
) -> list[dict[str, Any]]:
    """Fetch or return cached histories for a list of wallets."""
    return [ingest_wallet(wallet, session=session) for wallet in wallets]


def main() -> None:
    parser = argparse.ArgumentParser(description="Cache TronGrid account transaction history")
    parser.add_argument("wallets", nargs="+", help="TRON wallet addresses")
    args = parser.parse_args()
    results = ingest_wallets(args.wallets)
    print(json.dumps({"wallets": [item["wallet"] for item in results], "cached_or_fetched": len(results)}))


if __name__ == "__main__":
    main()
