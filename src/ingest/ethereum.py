"""Cached Etherscan V2 transaction ingestion for Ethereum mainnet wallets."""

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import requests

from src.config import RAW_DATA_DIR, get_api_key

API_URL = "https://api.etherscan.io/v2/api"
CHAIN_ID = "1"
ENDPOINTS = {
    "normal": "txlist",
    "token": "tokentx",
}
NFT_ACTIONS = ("tokennfttx", "token1155tx")
PAGE_SIZE = 1000
MAX_ATTEMPTS = 5
REQUEST_INTERVAL = 0.4  # 2.5 calls/second, below the free-tier 3 calls/second cap.
_last_request_at: float | None = None


class EtherscanError(RuntimeError):
    """Raised when Etherscan returns an unusable response."""


def _pace_request() -> None:
    global _last_request_at
    now = time.monotonic()
    if _last_request_at is not None:
        wait = REQUEST_INTERVAL - (now - _last_request_at)
        if wait > 0:
            time.sleep(wait)
    _last_request_at = time.monotonic()


def _response_category(payload: Any) -> str:
    if not isinstance(payload, dict):
        return "provider_error"
    result = payload.get("result")
    if payload.get("status") == "1" and isinstance(result, list):
        return "success"
    summary = " ".join(str(value) for value in (payload.get("message"), result) if value).lower()
    if "no transactions found" in summary:
        return "empty"
    if any(term in summary for term in ("rate limit", "max rate", "too many requests")):
        return "rate_limit"
    if any(term in summary for term in ("temporarily unavailable", "try again", "timeout", "server busy")):
        return "transient"
    return "provider_error"


def _request_page(params: dict[str, str], *, session: Any = requests) -> list[dict[str, Any]]:
    for attempt in range(MAX_ATTEMPTS):
        try:
            _pace_request()
            response = session.get(API_URL, params=params, timeout=30)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == MAX_ATTEMPTS - 1:
                raise EtherscanError("Etherscan request failed after retries") from exc
            time.sleep(min(2**attempt, 30))
            continue

        category = _response_category(payload)
        if category == "success":
            return payload["result"]
        if category == "empty":
            return []
        if attempt == MAX_ATTEMPTS - 1:
            if category == "rate_limit":
                raise EtherscanError("Etherscan rate limit persisted after retries")
            if category == "transient":
                raise EtherscanError("Etherscan transient provider error persisted after retries")
            raise EtherscanError("Etherscan provider error persisted after retries")
        time.sleep(min(2**attempt, 30))
    raise EtherscanError("Etherscan request failed")


def _fetch_action(wallet: str, action: str, api_key: str, *, session: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        params = {
            "chainid": CHAIN_ID,
            "module": "account",
            "action": action,
            "address": wallet,
            "startblock": "0",
            "endblock": "99999999",
            "page": str(page),
            "offset": str(PAGE_SIZE),
            "sort": "asc",
            "apikey": api_key,
        }
        batch = _request_page(params, session=session)
        rows.extend(batch)
        if len(batch) < PAGE_SIZE:
            return rows
        page += 1


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def ingest_wallet(
    wallet: str,
    *,
    api_key: str | None = None,
    cache_dir: Path | None = None,
    session: Any = requests,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch and cache complete normal, token, and NFT transfer histories."""
    address = wallet.strip().lower()
    if not address.startswith("0x") or len(address) != 42:
        raise ValueError("wallet must be a 42-character Ethereum address")
    directory = cache_dir or RAW_DATA_DIR / "ethereum"
    cache = directory / f"{address}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    key = api_key or get_api_key("ETHERSCAN_API_KEY")
    if not key:
        raise EtherscanError("ETHERSCAN_API_KEY is not configured")

    # Do not publish a cache unless every requested endpoint completed.
    result = {
        name: _fetch_action(address, action, key, session=session)
        for name, action in ENDPOINTS.items()
    }
    result["nft"] = [
        row
        for action in NFT_ACTIONS
        for row in _fetch_action(address, action, key, session=session)
    ]
    _atomic_json(cache, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wallets", nargs="*", help="Ethereum wallet addresses")
    parser.add_argument("--wallets-file", type=Path, help="UTF-8 file with one wallet per line")
    args = parser.parse_args(argv)
    wallets = list(args.wallets)
    if args.wallets_file:
        wallets.extend(
            line.strip()
            for line in args.wallets_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    if not wallets:
        parser.error("provide at least one wallet or --wallets-file")
    for wallet in wallets:
        result = ingest_wallet(wallet)
        print(f"{wallet.lower()}: normal={len(result['normal'])} token={len(result['token'])} nft={len(result['nft'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
