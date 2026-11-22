import json
import os
import socket

import numpy as np
import pytest
import torch
import torch.multiprocessing as mp

from src.model.eval import classification_metrics, select_threshold
from src.model.gnn import GraphSAGE
from src.model.train import fit_train_scaler, load_snapshot, train_from_manifest


def _run_gloo_rank(rank, port, manifest, output_dir):
    os.environ["MASTER_ADDR"] = "127.0.0.1"
    os.environ["MASTER_PORT"] = str(port)
    os.environ["WORLD_SIZE"] = "2"
    os.environ["RANK"] = str(rank)
    os.environ["LOCAL_RANK"] = str(rank)
    train_from_manifest(
        manifest, output_dir, epochs=1, batch_size=1, hidden_channels=4,
        seed=42, smoke_assert_ddp=True,
    )


def _save_snapshot(path, source="elliptic", chain="bitcoin"):
    # Six nodes with explicit temporal split masks and two isolated nodes.
    x = torch.tensor(
        [[0.0, 0.0], [1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [100.0, 100.0], [200.0, 200.0]],
        dtype=torch.float32,
    )
    y = torch.tensor([0, 1, 0, 1, 0, -1], dtype=torch.long)
    payload = {
        "x": x,
        "edge_index": torch.tensor([[0, 1, 2, 3], [1, 0, 3, 2]], dtype=torch.long),
        "y": y,
        "train_mask": torch.tensor([True, True, False, False, False, False]),
        "val_mask": torch.tensor([False, False, True, True, False, False]),
        "test_mask": torch.tensor([False, False, False, False, True, False]),
        "chain": chain,
        "source": source,
        "time_step": 1,
        "wallets": [f"wallet-{i}" for i in range(6)],
    }
    torch.save(payload, path)
    return payload


def test_graphsage_handles_empty_edges_and_isolated_nodes():
    model = GraphSAGE(in_channels=3, hidden_channels=4, dropout=0)
    logits = model(torch.ones((2, 3)), torch.empty((2, 0), dtype=torch.long))
    assert logits.shape == (2, 2)
    assert torch.isfinite(logits).all()


def test_scaler_uses_only_train_mask_and_allowed_training_sources(tmp_path):
    path = tmp_path / "train.pt"
    payload = _save_snapshot(path)
    mean, scale, count = fit_train_scaler([path])
    assert count == 2
    assert torch.equal(mean, payload["x"][:2].mean(dim=0))
    # The held-out large values do not distort the train-only scale.
    assert scale[0].item() < 1
    assert load_snapshot(path)["x"].shape == (6, 2)

    heldout = tmp_path / "heldout.pt"
    _save_snapshot(heldout, source="heldout-xblock")
    with pytest.raises(ValueError, match="no labeled train nodes"):
        fit_train_scaler([heldout])


def test_validation_threshold_and_single_class_metrics_are_defined():
    threshold, f1 = select_threshold(np.array([0, 1, 0, 1]), np.array([0.1, 0.9, 0.8, 0.7]))
    assert threshold == pytest.approx(0.7)
    assert f1 == pytest.approx(0.8)
    metrics = classification_metrics(np.array([0, 0]), np.array([0.2, 0.3]), 0.5)
    assert metrics["f1"] == 0.0
    assert metrics["roc_auc"] is None
    assert metrics["average_precision"] is None
    assert select_threshold(np.array([0, 0]), np.array([0.2, 0.3])) == (1.0, 0.0)


def test_cpu_training_writes_real_metrics_and_checkpoint(tmp_path):
    snapshot = tmp_path / "snapshot.pt"
    _save_snapshot(snapshot)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"snapshots": [snapshot.name]}), encoding="utf-8")
    out = tmp_path / "output"
    result = train_from_manifest(manifest, out, epochs=2, batch_size=1, hidden_channels=4, seed=42)

    assert result is not None
    assert result["selection"]["metric"] == "validation_f1"
    assert result["training"]["scaler_train_nodes"] == 2
    assert result["test"]["overall"]["count"] == 1
    assert result["bitcoin_only"]["overall"]["count"] == 1
    assert (out / "gnn_checkpoint.pt").is_file()
    checkpoint = torch.load(out / "gnn_checkpoint.pt", map_location="cpu", weights_only=True)
    assert isinstance(checkpoint["torch_version"], str)
    metrics = json.loads((out / "model_eval.json").read_text(encoding="utf-8"))
    assert metrics["provenance"]["snapshot_sources"] == ["elliptic"]
    assert metrics["evaluation_cohorts"]["validation_sources"] == ["elliptic"]
    assert metrics["training"]["rank_execution"][0]["optimization_steps"] > 0
    assert "cuda_version" in metrics["provenance"]


def test_requested_absent_source_fails_clearly(tmp_path):
    snapshot = tmp_path / "snapshot.pt"
    _save_snapshot(snapshot)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"snapshots": [snapshot.name]}), encoding="utf-8")
    with pytest.raises(ValueError, match="absent from manifest"):
        train_from_manifest(manifest, tmp_path / "out", train_sources={"xblock"})


def test_manifest_rejects_paths_that_escape_parent(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"snapshots": ["../escape.pt"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="escapes"):
        train_from_manifest(manifest, tmp_path / "out")


def test_two_rank_gloo_training_updates_both_ranks(tmp_path):
    if not torch.distributed.is_gloo_available():
        pytest.skip("PyTorch was built without Gloo")
    snapshot = tmp_path / "snapshot.pt"
    _save_snapshot(snapshot)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"snapshots": [snapshot.name]}), encoding="utf-8")
    output = tmp_path / "ddp-output"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    mp.spawn(_run_gloo_rank, args=(port, str(manifest), str(output)), nprocs=2, join=True)
    assert (output / "gnn_checkpoint.pt").is_file()
    metrics = json.loads((output / "model_eval.json").read_text(encoding="utf-8"))
    assert metrics["training"]["epochs"] == 1
    assert [item["optimization_steps"] > 0 for item in metrics["training"]["rank_execution"]] == [True, True]
