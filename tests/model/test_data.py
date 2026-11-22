import pandas as pd
import pytest
import torch

from scripts.prepare_features import validate_eth_source_disjoint
from src.model.data import build_snapshots, load_common_csv, load_elliptic, normalize_labels


def test_snapshots_are_causal_and_score_known_wallets_once():
    edges = pd.DataFrame({"from_addr": ["a", "c", "d"], "to_addr": ["b", "a", "c"], "time_step": [1, 2, 3]})
    labels = pd.DataFrame({"wallet": ["a", "b", "c", "d"], "label": [1, 0, 1, -1]})
    snapshots = build_snapshots(edges, labels, source="xblock", chain="ethereum")

    assert [s["time_step"] for s in snapshots] == [1, 2, 3]
    assert snapshots[0]["wallets"] == ["a", "b"]
    assert snapshots[1]["wallets"] == ["a", "c"]
    assert snapshots[2]["wallets"] == ["c", "d"]
    assert snapshots[0]["edge_index"].dtype == torch.long
    assert snapshots[0]["edge_index"].tolist() == [[0, 1], [1, 0]]
    assert snapshots[0]["x"].dtype == torch.float32
    assert all(s["x"].shape[1] == 3 for s in snapshots)
    assert snapshots[0]["train_mask"].tolist() == [True, True]
    assert snapshots[1]["val_mask"].tolist() == [False, True]
    assert snapshots[2]["test_mask"].tolist() == [False, False]
    assert sum(int(s[k].sum()) for s in snapshots for k in ("train_mask", "val_mask", "test_mask")) == 3
    assert snapshots[2]["x"][1].tolist() == pytest.approx([0.0, 0.6931472, 0.6931472])


def test_mutual_neighbors_are_counted_once_and_self_loops_are_ignored():
    edges = pd.DataFrame({"from_addr": ["a", "b", "a"], "to_addr": ["b", "a", "a"], "time_step": [1, 1, 1]})
    labels = pd.DataFrame({"wallet": ["a", "b"], "label": [1, 0]})
    snapshot = build_snapshots(edges, labels, "xblock", "ethereum")[0]

    assert snapshot["edge_index"].shape == (2, 2)
    torch.testing.assert_close(snapshot["x"], torch.full((2, 3), 0.6931472))


def test_empty_graph_and_explicit_isolate_keep_zero_features_and_label_time():
    labels = pd.DataFrame({"wallet": ["quiet"], "label": [0], "time_step": [2]})
    snapshots = build_snapshots(pd.DataFrame(columns=["from_addr", "to_addr", "time_step"]), labels, "elliptic", "bitcoin")

    assert len(snapshots) == 1
    assert snapshots[0]["x"].tolist() == [[0.0, 0.0, 0.0]]
    assert snapshots[0]["edge_index"].shape == (2, 0)
    assert snapshots[0]["time_step"] == 2
    assert snapshots[0]["train_mask"].tolist() == [True]


def test_labels_preserve_official_unknown_and_reject_missing_or_unrecognized():
    assert normalize_labels(["1", "2", "3", "unknown", "?", "0"]) == [1, 0, -1, -1, -1, 0]
    with pytest.raises(ValueError, match="unrecognized label"):
        normalize_labels([None])


def test_invalid_times_and_duplicate_edges_are_handled():
    labels = pd.DataFrame({"wallet": ["a", "b"], "label": [0, 1]})
    with pytest.raises(ValueError, match="time_step"):
        build_snapshots(pd.DataFrame({"from_addr": ["a"], "to_addr": ["b"], "time_step": [float("nan")]}), labels, "xblock", "ethereum")
    duplicate = pd.DataFrame({"from_addr": ["a", "a"], "to_addr": ["b", "b"], "time_step": [1, 1]})
    assert build_snapshots(duplicate, labels, "xblock", "ethereum")[0]["edge_index"].shape == (2, 2)


def test_timezone_aware_edge_timestamps_are_normalized_to_utc_seconds():
    edges = pd.DataFrame({"from_addr": ["a"], "to_addr": ["b"], "time_step": ["2026-01-01T00:00:00+00:00"]})
    labels = pd.DataFrame({"wallet": ["a", "b"], "label": [1, 0]})
    snapshot = build_snapshots(edges, labels, "xblock", "ethereum")[0]
    assert snapshot["time_step"] == 1767225600


def test_loader_uses_minimum_of_unsorted_wallet_metadata_times(tmp_path):
    pd.DataFrame({"address": ["wallet-a", "wallet-a"], "Time step": [3, 1]}).to_csv(tmp_path / "wallets_features.csv", index=False)
    pd.DataFrame({"address": ["wallet-a"], "class": ["3"]}).to_csv(tmp_path / "wallets_classes.csv", index=False)
    pd.DataFrame(columns=["input_address", "txId"]).to_csv(tmp_path / "AddrTx_edgelist.csv", index=False)
    pd.DataFrame(columns=["txId", "output_address"]).to_csv(tmp_path / "TxAddr_edgelist.csv", index=False)
    pd.DataFrame(columns=["txId", "Time step"]).to_csv(tmp_path / "txs_features.csv", index=False)

    _, labels = load_elliptic(tmp_path, max_edges=10)
    assert labels.loc[0, "time_step"] == 1
    assert labels.loc[0, "label"] == -1


def test_csv_row_cap_fails_instead_of_silently_truncating(tmp_path):
    edges_path = tmp_path / "edges.csv"
    labels_path = tmp_path / "labels.csv"
    pd.DataFrame({"from_addr": ["a", "b", "c"], "to_addr": ["b", "c", "d"], "time_step": [1, 1, 2]}).to_csv(edges_path, index=False)
    pd.DataFrame({"wallet": ["a"], "label": [1]}).to_csv(labels_path, index=False)
    with pytest.raises(ValueError, match="row limit"):
        load_common_csv(edges_path, labels_path, max_edges=2)


def test_ethereum_inputs_normalize_addresses_and_reject_unobserved_known_labels(tmp_path):
    edges_path, labels_path = tmp_path / "edges.csv", tmp_path / "labels.csv"
    pd.DataFrame({"from_addr": ["0xAbC"], "to_addr": ["0xDeF"], "time_step": [1]}).to_csv(edges_path, index=False)
    pd.DataFrame({"wallet": ["0xABC", "0xMissing"], "label": [1, -1]}).to_csv(labels_path, index=False)
    edges, labels = load_common_csv(edges_path, labels_path)

    assert edges.loc[0, "from_addr"] == "0xabc"
    assert labels["wallet"].tolist() == ["0xabc"]

    pd.DataFrame({"wallet": ["0xMissing"], "label": [0]}).to_csv(labels_path, index=False)
    with pytest.raises(ValueError, match="no edge observation"):
        load_common_csv(edges_path, labels_path)


def test_eth_source_overlap_rejects_supervised_wallets_but_allows_shared_context():
    context_edges = pd.DataFrame({"from_addr": ["0xcontext"], "to_addr": ["0xcontext"], "time_step": [1]})
    left_labels = pd.DataFrame({"wallet": ["0xa"], "label": [1]})
    right_labels = pd.DataFrame({"wallet": ["0xb"], "label": [0]})
    validate_eth_source_disjoint([
        ("xblock", "ethereum", context_edges, left_labels),
        ("poison-hunter", "ethereum", context_edges, right_labels),
    ])

    duplicate = pd.DataFrame({"wallet": ["0xa"], "label": [1]})
    with pytest.raises(ValueError, match="supervised Ethereum wallet overlap"):
        validate_eth_source_disjoint([
            ("xblock", "ethereum", context_edges, left_labels),
            ("poison-hunter", "ethereum", context_edges, duplicate),
        ])
