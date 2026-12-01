import json

import pandas as pd

from scripts.rank_eval import evaluate, run


def test_ranking_ties_are_resolved_by_stable_address_and_report_score_only_policy():
    frame = pd.DataFrame(
        {
            "address": ["c", "a", "b", "d"],
            "split": ["test_pressure"] * 4,
            "isp": [1, 1, 0, 0],
            "score": [0.9, 0.9, 0.9, 0.1],
        }
    )
    result = evaluate(frame, bootstrap_resamples=30)
    assert result["ranking_policy"] == "score descending, address ascending for ties"
    assert result["precision_at_k"]["20"]["alerts"] == 4
    assert result["exact_alert_thresholds"]["20"]["score_only_attainable"] is False
    assert result["exact_alert_thresholds"]["20"]["exact_top_k_attainable"] is True
    assert result["exact_alert_thresholds"]["20"]["selected_addresses"] == ["a", "b", "c", "d"]


def test_metrics_and_bootstrap_are_deterministic_on_tiny_synthetic_data():
    frame = pd.DataFrame(
        {
            "address": [f"w{i}" for i in range(8)],
            "split": ["test_pressure"] * 8,
            "isp": [1, 1, 0, 0, 1, 0, 0, 0],
            "score": [0.95, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2],
        }
    )
    one = evaluate(frame, bootstrap_resamples=40)
    two = evaluate(frame, bootstrap_resamples=40)
    assert one == two
    assert one["roc_auc"]["value"] == 13 / 15
    assert 0 <= one["average_precision"]["value"] <= 1
    assert one["precision_at_k"]["20"]["per_10000_wallets"] == 3750.0
    assert one["fpr_at_80_percent_recall"]["recall"] >= 0.8
    assert one["bootstrap"]["resamples"] == 40


def test_run_writes_json_and_markdown(tmp_path):
    pred_dir = tmp_path / "preds"
    pred_dir.mkdir()
    pd.DataFrame(
        {
            "address": ["a", "b", "c", "d"],
            "split": ["test_pressure"] * 4,
            "isp": [1, 0, 0, 1],
            "score": [0.8, 0.6, 0.4, 0.2],
        }
    ).to_csv(pred_dir / "predictions_test_pressure.csv", index=False)
    out = tmp_path / "result.json"
    run(pred_dir, out, bootstrap_resamples=20)
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["cohort"] == "test_pressure"
    assert out.with_suffix(".md").is_file()
