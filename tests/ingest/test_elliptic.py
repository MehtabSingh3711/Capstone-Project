import pandas as pd

from src.ingest.elliptic import label_distribution, load_elliptic


def test_load_elliptic_joins_and_normalizes_labels(tmp_path):
    features_path = tmp_path / "features.csv"
    classes_path = tmp_path / "classes.csv"
    pd.DataFrame(
        {"txId": [11, 12, 13], "Time step": [1, 1, 2], "feature": [0.1, 0.2, 0.3]}
    ).to_csv(features_path, index=False)
    pd.DataFrame({"txId": [13, 11, 12], "class": [3, 1, 2]}).to_csv(classes_path, index=False)

    frame = load_elliptic(features_path, classes_path)

    assert frame[["transaction_id", "time_step", "class_id", "label"]].to_dict("records") == [
        {"transaction_id": 11, "time_step": 1, "class_id": 1, "label": "illicit"},
        {"transaction_id": 12, "time_step": 1, "class_id": 2, "label": "licit"},
        {"transaction_id": 13, "time_step": 2, "class_id": 3, "label": "unknown"},
    ]
    assert label_distribution(frame) == {"licit": 1, "illicit": 1, "unknown": 1}
