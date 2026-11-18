import pandas as pd

from src.signals.quality import check_features


def _valid_frame():
    index = pd.MultiIndex.from_tuples(
        [("a", "ethereum"), ("b", "ethereum")], names=["wallet", "chain"]
    )
    return pd.DataFrame(
        {
            "in_degree": [0, 1],
            "out_degree": [1, 0],
            "unique_counterparties": [1, 1],
            "avg_hold_seconds": [0.0, 5.0],
            "matched_outflow_count": [0, 1],
            "unusually_fast": [False, True],
            "distance_to_known_bad": [1, 0],
            "distance_risk": [0.36, 1.0],
        },
        index=index,
    )


def test_quality_reports_outliers_without_failing_valid_graph_values():
    frame = _valid_frame()
    frame = pd.concat([frame, frame.assign(out_degree=2), frame.assign(out_degree=3)])
    frame.index = pd.MultiIndex.from_tuples(
        [(f"w{i}", "ethereum") for i in range(len(frame))], names=["wallet", "chain"]
    )
    frame.iloc[-1, frame.columns.get_loc("out_degree")] = 1000

    report = check_features(frame)

    assert report["passed"]
    assert report["violations"]["negative_values"] == 0
    assert report["outlier_counts"]["out_degree"] == 1


def test_quality_finds_corrupt_values_and_duplicate_wallet_chain_keys():
    frame = _valid_frame()
    frame.loc[("a", "ethereum"), "distance_risk"] = 1.5
    frame["in_degree"] = frame["in_degree"].astype(float)
    frame.loc[("b", "ethereum"), "in_degree"] = -1.5
    frame["matched_outflow_count"] = frame["matched_outflow_count"].astype(float)
    frame.loc[("b", "ethereum"), "matched_outflow_count"] = float("inf")
    frame.index = pd.MultiIndex.from_tuples(
        [("a", "ethereum"), ("a", "ethereum")], names=["wallet", "chain"]
    )

    report = check_features(frame)

    assert not report["passed"]
    assert report["violations"]["duplicate_keys"] == 1
    assert report["violations"]["negative_values"] == 1
    assert report["violations"]["non_integer_counts"] == 1
    assert report["violations"]["non_finite_values"] == 1
    assert report["violations"]["distance_risk_out_of_range"] == 1
