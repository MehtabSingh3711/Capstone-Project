from decimal import Decimal

import pandas as pd
import pytest

from src.schema import TRANSACTION_COLUMNS, validate_transactions


def test_fixed_column_order_and_valid_nullable_fields():
    frame = pd.DataFrame([{
        "chain": "tron", "tx_hash": "0xabc", "ts_utc": "2024-01-01T00:00:00Z",
        "from_addr": "Tfrom", "to_addr": None, "asset": "TOK", "amount": None,
        "token_contract": "Tcontract", "kind": "token", "nft_token_id": None, "block": None,
    }], columns=TRANSACTION_COLUMNS)
    result = validate_transactions(frame)
    assert list(result.columns) == TRANSACTION_COLUMNS
    assert pd.isna(result.loc[0, "to_addr"])


def test_rejects_unknown_kind_and_missing_required_fields():
    base = {"chain": "tron", "tx_hash": "abc", "ts_utc": "2024-01-01T00:00:00Z", "from_addr": "T", "to_addr": "U", "asset": "TRX", "amount": Decimal("1"), "token_contract": None, "kind": "native", "nft_token_id": None, "block": 1}
    with pytest.raises(Exception):
        validate_transactions(pd.DataFrame([{**base, "kind": "unknown"}], columns=TRANSACTION_COLUMNS))
    with pytest.raises(Exception):
        validate_transactions(pd.DataFrame([{**base, "tx_hash": None}], columns=TRANSACTION_COLUMNS))


def test_missing_block_allowed_only_for_tron_token_events():
    base = {"chain": "tron", "tx_hash": "abc", "ts_utc": "2024-01-01T00:00:00Z", "from_addr": "T", "to_addr": "U", "asset": "TRX", "amount": Decimal("1"), "token_contract": None, "kind": "native", "nft_token_id": None, "block": None}
    with pytest.raises(Exception):
        validate_transactions(pd.DataFrame([base], columns=TRANSACTION_COLUMNS))
    allowed = {**base, "kind": "token", "token_contract": "Tcontract"}
    assert pd.isna(validate_transactions(pd.DataFrame([allowed], columns=TRANSACTION_COLUMNS)).loc[0, "block"])
