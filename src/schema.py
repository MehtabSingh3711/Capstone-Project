"""Shared transaction table validation for Team A ingestion."""

from __future__ import annotations

import pandas as pd
import pandera as pa

TRANSACTION_COLUMNS = [
    "chain", "tx_hash", "ts_utc", "from_addr", "to_addr", "asset", "amount",
    "token_contract", "kind", "nft_token_id", "block",
]

TRANSACTION_SCHEMA = pa.DataFrameSchema(
    {
        "chain": pa.Column(str, checks=pa.Check.isin(["tron", "ethereum"]), nullable=False),
        "tx_hash": pa.Column(str, nullable=False),
        "ts_utc": pa.Column(checks=pa.Check(lambda values: "UTC" in str(values.dtype)), nullable=False),
        "from_addr": pa.Column(str, nullable=False),
        "to_addr": pa.Column(str, nullable=True),
        "asset": pa.Column(str, nullable=False),
        "amount": pa.Column(object, nullable=True),
        "token_contract": pa.Column(str, nullable=True),
        "kind": pa.Column(str, checks=pa.Check.isin(["native", "token", "nft"]), nullable=False),
        "nft_token_id": pa.Column(str, nullable=True),
        "block": pa.Column(pd.Int64Dtype(), checks=pa.Check.ge(0), nullable=True, coerce=True),
    },
    checks=[
        pa.Check(
            lambda frame: frame.loc[
                ~((frame["chain"] == "tron") & (frame["kind"] == "token")), "block"
            ].notna().all()
        )
    ],
    strict=True,
    ordered=True,
    coerce=False,
)


def validate_transactions(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a validated copy with timestamps normalized to UTC."""
    if list(frame.columns) != TRANSACTION_COLUMNS:
        raise pa.errors.SchemaError(
            TRANSACTION_SCHEMA,
            frame,
            f"columns must be exactly {TRANSACTION_COLUMNS} in contract order",
        )
    normalized = frame.copy()
    normalized["ts_utc"] = pd.to_datetime(normalized["ts_utc"], utc=True, errors="raise")
    return TRANSACTION_SCHEMA.validate(normalized, lazy=True)
