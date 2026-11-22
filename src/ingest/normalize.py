"""Normalize cached TRON and Ethereum responses to the shared event schema."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

import pandas as pd

from src.schema import TRANSACTION_COLUMNS, validate_transactions


def _timestamp(value: Any, *, milliseconds: bool = False) -> datetime:
    number = int(value)
    if milliseconds or number >= 100_000_000_000:
        number /= 1000
    return datetime.fromtimestamp(number, tz=timezone.utc)


def _amount(raw: Any, decimals: Any = 0) -> Decimal | None:
    if raw is None or raw == "":
        return None
    return Decimal(str(raw)).scaleb(-int(decimals or 0))


def _nft_quantity(raw: Any) -> Decimal | None:
    """Return only an explicit, valid NFT quantity; merged rows lack standard provenance."""
    try:
        quantity = _amount(raw)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if quantity is None or not quantity.is_finite() or quantity < 0:
        return None
    return quantity


def _ethereum_execution_failed(row: dict[str, Any]) -> bool:
    return str(row.get("isError", "")).strip() == "1" or str(
        row.get("txreceipt_status", "")
    ).strip() == "0"


def _tron_execution_failed(row: dict[str, Any]) -> bool:
    results = row.get("ret")
    return isinstance(results, list) and any(
        isinstance(result, dict)
        and str(result.get("contractRet", "")).upper() not in {"", "SUCCESS"}
        for result in results
    )


def _rows(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, list):
        for entry in value:
            if isinstance(entry, dict) and isinstance(entry.get("data"), list):
                yield from (row for row in entry["data"] if isinstance(row, dict))
            elif isinstance(entry, dict):
                yield entry


def _tron_address(value: str | None) -> str | None:
    if not value:
        return None
    if not value.startswith("41") or len(value) != 42:
        return value
    payload = bytes.fromhex(value)
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    integer = int.from_bytes(payload + checksum, "big")
    encoded = ""
    while integer:
        integer, remainder = divmod(integer, 58)
        encoded = alphabet[remainder] + encoded
    return "1" * (len(payload + checksum) - len((payload + checksum).lstrip(b"\0"))) + encoded


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    frame = pd.DataFrame.from_records(records, columns=TRANSACTION_COLUMNS)
    if not frame.empty:
        frame = frame.drop_duplicates(subset=TRANSACTION_COLUMNS, keep="first").reset_index(drop=True)
    return validate_transactions(frame)


def normalize_ethereum(payload: dict[str, Any]) -> pd.DataFrame:
    """Normalize Etherscan normal, ERC-20 and NFT event arrays."""
    records: list[dict[str, Any]] = []
    for row in _rows(payload.get("normal", [])):
        if _ethereum_execution_failed(row):
            continue
        records.append({
            "chain": "ethereum", "tx_hash": row.get("hash"), "ts_utc": _timestamp(row["timeStamp"]),
            "from_addr": (row.get("from") or "").lower(), "to_addr": (row.get("to") or None).lower() if row.get("to") else None,
            "asset": "ETH", "amount": _amount(row.get("value"), 18), "token_contract": None,
            "kind": "native", "nft_token_id": None, "block": int(row["blockNumber"]),
        })
    for row in _rows(payload.get("token", [])):
        symbol = row.get("tokenSymbol") or "UNKNOWN"
        records.append({
            "chain": "ethereum", "tx_hash": row.get("hash"), "ts_utc": _timestamp(row["timeStamp"]),
            "from_addr": (row.get("from") or "").lower(), "to_addr": (row.get("to") or None).lower() if row.get("to") else None,
            "asset": symbol, "amount": _amount(row.get("value"), row.get("tokenDecimal", 0)),
            "token_contract": (row.get("contractAddress") or "").lower() or None,
            "kind": "token", "nft_token_id": None, "block": int(row["blockNumber"]),
        })
    for row in _rows(payload.get("nft", [])):
        token_id = row.get("tokenID", row.get("tokenId"))
        amount = _nft_quantity(row.get("tokenValue"))
        records.append({
            "chain": "ethereum", "tx_hash": row.get("hash"), "ts_utc": _timestamp(row["timeStamp"]),
            "from_addr": (row.get("from") or "").lower(), "to_addr": (row.get("to") or None).lower() if row.get("to") else None,
            "asset": row.get("tokenSymbol") or "NFT", "amount": amount,
            "token_contract": (row.get("contractAddress") or "").lower() or None,
            "kind": "nft", "nft_token_id": str(token_id) if token_id is not None else None,
            "block": int(row["blockNumber"]),
        })
    return _frame(records)


def normalize_tron(payload: dict[str, Any]) -> pd.DataFrame:
    """Normalize paged TronGrid native and TRC-20 account event arrays."""
    records: list[dict[str, Any]] = []
    for row in _rows(payload.get("transactions", [])):
        if _tron_execution_failed(row):
            continue
        for contract in row.get("raw_data", {}).get("contract", []):
            if contract.get("type") not in {"TransferContract", "TransferAssetContract"}:
                continue
            value = contract.get("parameter", {}).get("value", {})
            asset = "TRX"
            raw_amount = value.get("amount")
            if contract.get("type") == "TransferAssetContract":
                asset = value.get("asset_name", "UNKNOWN")
                decimals = 0
            else:
                decimals = 6
            records.append({
                "chain": "tron", "tx_hash": row.get("txID"),
                "ts_utc": _timestamp(row["block_timestamp"]),
                "from_addr": _tron_address(value.get("owner_address")) or "",
                "to_addr": _tron_address(value.get("to_address")), "asset": asset,
                "amount": _amount(raw_amount, decimals), "token_contract": None,
                "kind": "native", "nft_token_id": None, "block": int(row["blockNumber"]),
            })
    block_by_tx = {
        row.get("txID"): row.get("blockNumber")
        for row in _rows(payload.get("transactions", []))
        if row.get("txID") is not None and row.get("blockNumber") is not None
    }
    for row in _rows(payload.get("trc20_transactions", [])):
        info = row.get("token_info") or {}
        records.append({
            "chain": "tron", "tx_hash": row.get("transaction_id"),
            "ts_utc": _timestamp(row["block_timestamp"]), "from_addr": row.get("from") or "",
            "to_addr": row.get("to") or None, "asset": info.get("symbol") or "UNKNOWN",
            "amount": _amount(row.get("value"), info.get("decimals", 0)),
            "token_contract": info.get("address") or None, "kind": "token",
            "nft_token_id": None,
            "block": (
                int(row.get("blockNumber", block_by_tx.get(row.get("transaction_id"))))
                if row.get("blockNumber", block_by_tx.get(row.get("transaction_id"))) is not None
                else None
            ),
        })
    return _frame(records)
