from datetime import datetime, timezone
from decimal import Decimal

import pandas as pd
import pytest

from src.ingest.normalize import normalize_ethereum, normalize_tron
from src.schema import TRANSACTION_COLUMNS, validate_transactions


def test_normalize_ethereum_mixed_rows_and_lowercase_addresses():
    data = {
        "normal": [{"hash": "0xABC", "timeStamp": "1700000000", "from": "0xA" * 0 + "0x" + "A" * 40, "to": "0x" + "B" * 40, "value": "123", "blockNumber": "7"}],
        "token": [{"hash": "0xdef", "timeStamp": "1700000001", "from": "0x" + "C" * 40, "to": "0x" + "D" * 40, "value": "12345", "tokenDecimal": "2", "tokenSymbol": "TOK", "contractAddress": "0x" + "E" * 40, "blockNumber": "8"}],
        "nft": [{"hash": "0xnft", "timeStamp": "1700000002", "from": "0x" + "F" * 40, "to": "0x" + "1" * 40, "tokenID": "42", "contractAddress": "0x" + "2" * 40, "tokenSymbol": "NFT", "blockNumber": "9"}],
    }
    result = normalize_ethereum(data)
    assert list(result.columns) == TRANSACTION_COLUMNS
    assert result.loc[0, "ts_utc"] == datetime.fromtimestamp(1700000000, timezone.utc)
    assert result.loc[0, "amount"] == Decimal("1.23E-16")
    assert result.loc[1, "amount"] == Decimal("123.45")
    assert result.loc[2, "kind"] == "nft"
    assert result.loc[2, "nft_token_id"] == "42"
    assert result.loc[0, "from_addr"] == ("0x" + "a" * 40)
    validate_transactions(result)


def test_normalize_tron_pages_and_native_hex_address():
    data = {
        "transactions": [{"data": [{"txID": "abc", "blockNumber": 12, "block_timestamp": 1700000000000, "raw_data": {"contract": [{"type": "TransferContract", "parameter": {"value": {"owner_address": "41" + "11" * 20, "to_address": "41" + "22" * 20, "amount": 1_500_000}}}]}}]}],
        "trc20_transactions": [{"data": [{"transaction_id": "def", "block_timestamp": 1700000000000, "from": "TFrom", "to": "TTo", "value": "12345", "token_info": {"address": "TToken", "symbol": "TOK", "decimals": 2}, "blockNumber": 13}]}],
    }
    result = normalize_tron(data)
    assert len(result) == 2
    assert result.loc[0, "amount"] == Decimal("1.5")
    assert result.loc[0, "asset"] == "TRX"
    assert result.loc[1, "amount"] == Decimal("123.45")
    assert result.loc[1, "kind"] == "token"
    validate_transactions(result)


def test_normalizer_empty_input_has_fixed_schema():
    result = normalize_ethereum({"normal": [], "token": [], "nft": []})
    assert list(result.columns) == TRANSACTION_COLUMNS
    assert result.empty
    validate_transactions(result)


def test_exact_duplicates_removed_but_distinct_nft_ids_preserved():
    base = {
        "hash": "0xsame", "timeStamp": "1700000000000", "from": "0x" + "a" * 40,
        "to": "0x" + "b" * 40, "contractAddress": "0x" + "c" * 40,
        "blockNumber": "3", "tokenSymbol": "NFT",
    }
    payload = {"normal": [], "token": [], "nft": [
        {**base, "tokenID": "1"}, {**base, "tokenID": "1"}, {**base, "tokenID": "2"},
    ]}
    result = normalize_ethereum(payload)
    assert len(result) == 2
    assert set(result["nft_token_id"]) == {"1", "2"}
    assert (result["ts_utc"].dt.tz is not None)


def test_tron_missing_block_stays_nullable_and_cache_lookup_recovers_block():
    token = {
        "transaction_id": "token-tx", "block_timestamp": 1700000000000,
        "from": "TFrom", "to": "TTo", "value": "10",
        "token_info": {"address": "TToken", "symbol": "TOK", "decimals": 0},
    }
    missing = normalize_tron({"transactions": [], "trc20_transactions": [{"data": [token]}]})
    assert pd.isna(missing.loc[0, "block"])
    assert validate_transactions(missing).loc[0, "block"] is pd.NA or pd.isna(validate_transactions(missing).loc[0, "block"])

    recovered = normalize_tron({
        "transactions": [{"data": [{"txID": "token-tx", "blockNumber": 45}]}],
        "trc20_transactions": [{"data": [token]}],
    })
    assert recovered.loc[0, "block"] == 45


def test_non_tron_token_rows_still_require_block():
    data = {"normal": [], "token": [{"hash": "0xt", "timeStamp": "1700000000", "from": "0x" + "a" * 40, "to": "0x" + "b" * 40, "value": "1", "tokenDecimal": "0", "tokenSymbol": "T", "contractAddress": "0x" + "c" * 40}], "nft": []}
    with pytest.raises(Exception):
        normalize_ethereum(data)


def test_nft_amount_requires_explicit_valid_token_value():
    base = {
        "hash": "0xnft-quantity", "timeStamp": "1700000000",
        "from": "0x" + "a" * 40, "to": "0x" + "b" * 40,
        "contractAddress": "0x" + "c" * 40, "blockNumber": "9",
        "tokenSymbol": "NFT", "tokenID": "7",
    }
    result = normalize_ethereum({
        "normal": [], "token": [], "nft": [
            base, {**base, "hash": "0xexplicit", "tokenValue": "3"},
            {**base, "hash": "0xinvalid", "tokenValue": "not-a-number"},
            {**base, "hash": "0xnegative", "tokenValue": "-1"},
        ],
    })
    amounts = result.set_index("tx_hash")["amount"]
    assert pd.isna(amounts["0xnft-quantity"])
    assert amounts["0xexplicit"] == Decimal("3")
    assert pd.isna(amounts["0xinvalid"])
    assert pd.isna(amounts["0xnegative"])


def test_failed_native_executions_are_excluded_but_legacy_rows_are_kept():
    eth_rows = [
        {"hash": "failed", "timeStamp": "1700000000", "from": "a", "value": "1", "blockNumber": "1", "isError": "1"},
        {"hash": "legacy", "timeStamp": "1700000000", "from": "a", "value": "1", "blockNumber": "2"},
    ]
    eth = normalize_ethereum({"normal": eth_rows, "token": [], "nft": []})
    assert list(eth["tx_hash"]) == ["legacy"]

    tron_rows = [
        {"txID": "failed", "blockNumber": 1, "block_timestamp": 1700000000000,
         "ret": [{"contractRet": "REVERT"}], "raw_data": {"contract": []}},
        {"txID": "legacy", "blockNumber": 2, "block_timestamp": 1700000000000,
         "raw_data": {"contract": [{"type": "TransferContract", "parameter": {"value": {"owner_address": "TFrom", "to_address": "TTo", "amount": 1}}}]}},
    ]
    tron = normalize_tron({"transactions": tron_rows, "trc20_transactions": []})
    assert list(tron["tx_hash"]) == ["legacy"]
