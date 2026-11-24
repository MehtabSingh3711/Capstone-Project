import json

import pandas as pd

from scripts.run_crosschain import (
    EXPORT_COLUMNS,
    build_clusters,
    export_crosschain_matches,
    generate_crosschain_matches,
)


def _positive_fixture():
    eth = "0xabc"
    tron = "TWallet"
    bridge_contract = "0xbridge"
    times = pd.to_datetime(
        ["2026-01-01T00:00:00Z", "2026-01-01T12:00:00Z", "2026-01-02T00:00:00Z"]
    )
    tx = pd.DataFrame(
        [
            {"chain": "ethereum", "tx_hash": "bridge-tx", "ts_utc": times[0], "from_addr": eth, "to_addr": bridge_contract, "kind": "native"},
            {"chain": "ethereum", "tx_hash": "eth-2", "ts_utc": times[1], "from_addr": eth, "to_addr": "0xother", "kind": "native"},
            {"chain": "ethereum", "tx_hash": "eth-3", "ts_utc": times[2], "from_addr": eth, "to_addr": "0xother", "kind": "native"},
            {"chain": "tron", "tx_hash": "tron-1", "ts_utc": times[0], "from_addr": tron, "to_addr": "Tother", "kind": "native"},
            {"chain": "tron", "tx_hash": "tron-2", "ts_utc": times[1], "from_addr": tron, "to_addr": "Tother", "kind": "native"},
            {"chain": "tron", "tx_hash": "tron-3", "ts_utc": times[2], "from_addr": tron, "to_addr": "Tother", "kind": "native"},
        ]
    )
    flagged = pd.DataFrame(
        [
            {"wallet": eth.upper().replace("0X", "0x"), "chain": "ethereum"},
            {"wallet": tron, "chain": "tron"},
            {"wallet": "TUnlinked", "chain": "tron"},
        ]
    )
    bridge = pd.DataFrame(
        [{"chain": "ethereum", "tx_hash": "bridge-tx", "wallet": eth,
          "counterpart_chain": "tron", "counterpart_wallet": tron,
          "protocol": "Example Bridge", "source_url": "https://example.test/tx",
          "verified": True}]
    )
    return tx, flagged, bridge


def test_verified_bridge_pair_is_scored_and_exported(tmp_path):
    tx, flagged, bridge = _positive_fixture()

    matches, metrics = generate_crosschain_matches(tx, flagged, bridge, {})

    assert metrics["cartesian_pairs"] == 2
    assert metrics["candidate_pairs"] == 1
    assert metrics["funding_available_pairs"] == 1
    assert len(matches) == 1
    assert matches.loc[0, "wallet_a"] == "0xabc"
    assert matches.loc[0, "wallet_b"] == "TWallet"
    assert matches.loc[0, "confidence"] >= 60
    assert json.loads(matches.loc[0, "evidence"])["accepted"] is True
    csv_path, parquet_path, json_path = export_crosschain_matches(matches, tmp_path)
    assert list(pd.read_csv(csv_path).columns) == EXPORT_COLUMNS
    assert list(pd.read_parquet(parquet_path).columns) == EXPORT_COLUMNS
    assert build_clusters(matches)[0]["cluster_id"] == "crosschain-000001"
    assert json.loads(json_path.read_text(encoding="utf-8"))[0]["eth_wallet"] == "0xabc"


def test_empty_candidates_write_typed_empty_exports_and_empty_clusters(tmp_path):
    tx = pd.DataFrame(columns=["chain", "tx_hash", "ts_utc", "from_addr", "to_addr", "kind"])
    flagged = pd.DataFrame([{"wallet": "0xabc", "chain": "ethereum"}, {"wallet": "TWallet", "chain": "tron"}])
    bridge = pd.DataFrame(columns=["chain", "tx_hash", "wallet", "counterpart_chain", "counterpart_wallet", "protocol", "source_url", "verified"])

    matches, metrics = generate_crosschain_matches(tx, flagged, bridge, {})
    csv_path, parquet_path, json_path = export_crosschain_matches(matches, tmp_path)

    assert metrics["cartesian_pairs"] == 1
    assert matches.empty
    assert list(pd.read_csv(csv_path).columns) == EXPORT_COLUMNS
    empty_parquet = pd.read_parquet(parquet_path)
    assert list(empty_parquet.columns) == EXPORT_COLUMNS
    assert str(empty_parquet["confidence"].dtype) == "float64"
    assert all(pd.api.types.is_string_dtype(empty_parquet[column].dtype) for column in EXPORT_COLUMNS if column != "confidence")
    assert json.loads(json_path.read_text(encoding="utf-8")) == []

