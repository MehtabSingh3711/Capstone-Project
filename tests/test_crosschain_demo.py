import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from scripts.run_crosschain_demo import DEMO_DIR, OUTPUT_FILES, _fixtures, run_demo
from src.schema import TRANSACTION_COLUMNS


def test_demo_regenerates_labeled_fixtures_and_matches(tmp_path):
    output = DEMO_DIR / f"_test_{tmp_path.name}"
    try:
        matches, clusters = run_demo(output)
        assert len(matches) == 20
        assert matches["expected_match"].tolist() == matches["actual_match"].tolist()
        assert matches["synthetic"].all()
        assert matches["actual_match"].sum() == 10
        assert matches.loc[matches["scenario"] == "timing_only_decoy", "actual_match"].eq(False).all()
        assert matches.loc[matches["scenario"] == "popular_exchange_decoy", "actual_match"].eq(False).all()
        timing_rows = matches.loc[matches["scenario"] == "timing_only_decoy"]
        exchange_rows = matches.loc[matches["scenario"] == "popular_exchange_decoy"]
        for row in timing_rows.itertuples():
            evidence = json.loads(row.evidence)
            assert evidence["timing_score"] > 0
            assert evidence["funding_available"] is False
        for row in exchange_rows.itertuples():
            evidence = json.loads(row.evidence)
            assert evidence["exchange_score"] > 0
            assert evidence["funding_available"] is False
        assert len(clusters) == 10
        match_file = pd.read_csv(output / OUTPUT_FILES["matches"])
        assert len(match_file) == 10
        assert match_file["actual_match"].all()
        transactions = pd.read_csv(output / OUTPUT_FILES["transactions"])
        assert list(transactions.columns) == TRANSACTION_COLUMNS
        assert transactions["from_addr"].str.startswith(("0xdemo", "TDEMO")).all()
        assert transactions["to_addr"].str.startswith(("0xdemo", "TDEMO")).all()
        bridges = pd.read_csv(output / OUTPUT_FILES["bridge"])
        assert bridges["synthetic"].all()
        assert json.loads((output / OUTPUT_FILES["clusters"]).read_text(encoding="utf-8"))["synthetic"]
    finally:
        if output.exists():
            import shutil

            shutil.rmtree(output)


def test_in_memory_transactions_use_normalized_types():
    _, transactions, _ = _fixtures()
    assert list(transactions.columns) == TRANSACTION_COLUMNS
    assert str(transactions["ts_utc"].dtype) == "datetime64[ns, UTC]"
    assert isinstance(transactions["amount"].iloc[0], Decimal)


def test_demo_output_cannot_target_real_exports(tmp_path):
    with pytest.raises(ValueError, match="under data/demo"):
        run_demo(Path("data/exports"))


def test_no_demo_rows_in_real_data_or_exports():
    exports_dir = DEMO_DIR.parent / "exports"
    demo_markers = ("0xdemo", "tdemo", "synthetic demo", "demo-")
    if not exports_dir.exists():
        return
    for path in exports_dir.rglob("*"):
        if path.suffix.lower() == ".csv":
            frame = pd.read_csv(path, dtype=str)
            text = "\n".join(frame.astype(str).to_numpy().ravel()).casefold()
        elif path.suffix.lower() == ".parquet":
            frame = pd.read_parquet(path)
            text = "\n".join(frame.astype(str).to_numpy().ravel()).casefold()
        elif path.suffix.lower() == ".json":
            text = path.read_text(encoding="utf-8").casefold()
        else:
            continue
        assert not any(marker in text for marker in demo_markers), f"demo content in {path}"
