import pandas as pd

from src.signals.connectivity import compute_connectivity


def test_compute_connectivity_scales_and_counts_distinct_chain_links():
    rows = [("ethereum", f"w{i:03}", f"w{i + 1:03}") for i in range(200)]
    rows.extend(
        [
            ("ethereum", "w000", "w001"),  # repeated link
            ("ethereum", "w001", "w001"),  # self-loop
            ("tron", "w000", "w001"),  # same labels, separate graph
            ("tron", "solo", None),
        ]
    )
    frame = pd.DataFrame(rows, columns=["chain", "from_addr", "to_addr"])

    result = compute_connectivity(frame)

    assert len(result) == 204
    assert result.loc[("w001", "ethereum")].to_dict() == {
        "in_degree": 1,
        "out_degree": 1,
        "unique_counterparties": 2,
    }
    assert result.loc[("w000", "ethereum"), "out_degree"] == 1
    assert result.loc[("w000", "tron"), "out_degree"] == 1
    assert result.loc[("solo", "tron")].to_dict() == {
        "in_degree": 0,
        "out_degree": 0,
        "unique_counterparties": 0,
    }
    assert result.notna().all().all()
