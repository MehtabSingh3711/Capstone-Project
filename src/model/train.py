"""Streaming training and evaluation utilities for snapshot GraphSAGE data."""

from __future__ import annotations

import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel

from .eval import classification_metrics, select_threshold
from .gnn import GraphSAGE

TRAIN_SOURCES = {"elliptic", "xblock", "poison-hunter"}
HELDOUT_SOURCES = {"heldout-xblock", "heldout-poison-hunter"}


def seed_everything(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)


def load_manifest(manifest_path: str | Path) -> tuple[list[Path], dict[str, Any]]:
    """Load the manifest contract: ``{"snapshots": [relative paths...]}``."""
    path = Path(manifest_path).expanduser().resolve()
    with path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict) or set(manifest) != {"snapshots"}:
        raise ValueError('manifest must contain exactly one key: "snapshots"')
    snapshots = manifest["snapshots"]
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError("manifest snapshots must be a non-empty list")
    paths = []
    for value in snapshots:
        if not isinstance(value, str) or not value:
            raise ValueError("snapshot paths must be non-empty strings")
        snapshot_path = Path(value)
        if snapshot_path.is_absolute():
            raise ValueError("snapshot paths must be relative to the manifest")
        resolved = (path.parent / snapshot_path).resolve()
        if not resolved.is_relative_to(path.parent):
            raise ValueError("snapshot path escapes the manifest directory")
        if not resolved.is_file():
            raise FileNotFoundError(resolved)
        paths.append(resolved)
    return paths, manifest


def load_snapshot(path: str | Path) -> dict[str, Any]:
    """Read and validate one prepared snapshot on CPU."""
    try:
        data = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:  # PyTorch before weights_only was introduced.
        data = torch.load(path, map_location="cpu")
    required = {
        "x", "edge_index", "y", "train_mask", "val_mask", "test_mask",
        "chain", "source", "time_step", "wallets",
    }
    missing = required.difference(data) if isinstance(data, dict) else required
    if missing:
        raise ValueError(f"snapshot missing keys: {sorted(missing)}")
    x, edge_index, y = data["x"], data["edge_index"], data["y"]
    if x.ndim != 2 or x.dtype != torch.float32:
        raise ValueError("x must be a rank-2 float32 tensor")
    if edge_index.ndim != 2 or edge_index.shape[0] != 2 or edge_index.dtype != torch.long:
        raise ValueError("edge_index must be a [2, edges] long tensor")
    if y.ndim != 1 or y.shape[0] != x.shape[0] or y.dtype != torch.long:
        raise ValueError("y must be a node-aligned long tensor")
    if edge_index.numel() and (edge_index.min() < 0 or edge_index.max() >= x.shape[0]):
        raise ValueError("edge_index contains a node outside x")
    for key in ("train_mask", "val_mask", "test_mask"):
        mask = data[key]
        if mask.ndim != 1 or mask.shape[0] != x.shape[0] or mask.dtype != torch.bool:
            raise ValueError(f"{key} must be a node-aligned bool tensor")
    if (data["train_mask"] & data["val_mask"]).any() or (
        data["train_mask"] & data["test_mask"]
    ).any() or (data["val_mask"] & data["test_mask"]).any():
        raise ValueError("train, validation, and test masks must be disjoint")
    if not torch.isin(y, torch.tensor([-1, 0, 1], dtype=torch.long)).all():
        raise ValueError("labels must be binary 0/1 or -1 for unknown")
    if len(data["wallets"]) != x.shape[0]:
        raise ValueError("wallets must have one entry per node")
    if not torch.isfinite(x).all():
        raise ValueError("x contains non-finite feature values")
    return data


def _meta_string(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        if len(value) != 1:
            raise ValueError("chain/source metadata must be scalar per snapshot")
        value = value[0]
    return str(value).lower()


def fit_train_scaler(
    paths: list[Path], train_sources: set[str] | None = None
) -> tuple[torch.Tensor, torch.Tensor, int]:
    """Compute feature mean/std using only labeled training nodes."""
    total: torch.Tensor | None = None
    squares: torch.Tensor | None = None
    count = 0
    feature_count = None
    allowed_sources = TRAIN_SOURCES if train_sources is None else train_sources
    for path in paths:
        data = load_snapshot(path)
        source = _meta_string(data["source"])
        if source not in allowed_sources:
            continue
        mask = data["train_mask"] & (data["y"] >= 0)
        values = data["x"][mask].to(torch.float64)
        if values.numel() == 0:
            continue
        if feature_count is None:
            feature_count = data["x"].shape[1]
        if feature_count != data["x"].shape[1]:
            raise ValueError("all snapshots must have the same feature count")
        part_sum = values.sum(0)
        part_sq = values.square().sum(0)
        total = part_sum if total is None else total + part_sum
        squares = part_sq if squares is None else squares + part_sq
        count += values.shape[0]
    if not count or total is None or squares is None:
        raise ValueError("no labeled train nodes in the allowed training sources")
    mean = total / count
    variance = (squares / count - mean.square()).clamp_min(0)
    scale = variance.sqrt()
    scale[scale < 1e-12] = 1.0
    return mean.float(), scale.float(), count


def fit_class_weights(
    paths: list[Path], train_sources: set[str] | None = None
) -> torch.Tensor:
    """Compute inverse-frequency weights from labeled train nodes only."""
    counts = torch.zeros(2, dtype=torch.float64)
    allowed_sources = TRAIN_SOURCES if train_sources is None else train_sources
    for path in paths:
        data = load_snapshot(path)
        if _meta_string(data["source"]) not in allowed_sources:
            continue
        labels = data["y"][data["train_mask"]]
        labels = labels[(labels == 0) | (labels == 1)]
        if labels.numel():
            counts += torch.bincount(labels, minlength=2).to(torch.float64)
    if not counts.sum():
        raise ValueError("no labeled train nodes for class weights")
    weights = torch.zeros_like(counts)
    present = counts > 0
    weights[present] = counts.sum() / (present.sum() * counts[present])
    return weights.float()


def _distributed_predictions(
    model: torch.nn.Module,
    paths: list[Path],
    mean: torch.Tensor,
    scale: torch.Tensor,
    device: torch.device,
    mask_key: str,
    rank: int,
    world_size: int,
    sources: set[str] | None = None,
) -> list[dict[str, Any]]:
    gathered: list[dict[str, Any]] = []
    model.eval()
    with torch.no_grad():
        for path in paths:
            data = load_snapshot(path)
            source_name = _meta_string(data["source"])
            if sources is not None and source_name not in sources:
                continue
            mask = data[mask_key] & (data["y"] >= 0)
            indices = torch.nonzero(mask, as_tuple=False).flatten()
            local_indices = indices[rank::world_size]
            x = ((data["x"] - mean) / scale).to(device)
            edges = data["edge_index"].to(device)
            logits = model(x, edges)
            if local_indices.numel():
                probs = torch.softmax(logits[local_indices.to(device)], dim=1)[:, 1]
                records = {
                    "y": data["y"][local_indices].numpy(),
                    "p": probs.cpu().numpy(),
                }
            else:
                records = {"y": np.empty(0, dtype=np.int64), "p": np.empty(0)}
            item = {
                "source": source_name,
                "chain": _meta_string(data["chain"]),
                "time_step": str(data["time_step"]),
                **records,
            }
            if world_size > 1:
                pieces: list[dict[str, Any] | None] = [None] * world_size
                dist.all_gather_object(pieces, item)
                merged = {
                    key: np.concatenate([piece[key] for piece in pieces])
                    for key in ("y", "p")
                }
                if rank == 0:
                    gathered.append({**item, **merged})
            elif rank == 0:
                gathered.append(item)
    return gathered


def _metrics_by_key(records: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        groups[(item["source"], item["chain"])].append(item)
    output: dict[str, Any] = {}
    all_y: list[np.ndarray] = []
    all_p: list[np.ndarray] = []
    for (source, chain), items in sorted(groups.items()):
        y = np.concatenate([it["y"] for it in items])
        p = np.concatenate([it["p"] for it in items])
        if y.size:
            output[f"{source}:{chain}"] = classification_metrics(y, p, threshold)
            all_y.append(y)
            all_p.append(p)
    if all_y:
        output["overall"] = classification_metrics(
            np.concatenate(all_y), np.concatenate(all_p), threshold
        )
    return output


def train_from_manifest(
    manifest_path: str | Path,
    output_dir: str | Path,
    *,
    epochs: int = 20,
    batch_size: int = 256,
    hidden_channels: int = 64,
    learning_rate: float = 1e-3,
    seed: int = 42,
    train_sources: set[str] | None = None,
    smoke_assert_ddp: bool = False,
) -> dict[str, Any] | None:
    """Fit on train masks, select threshold/checkpoint on validation masks, test once."""
    if epochs < 1 or batch_size < 1:
        raise ValueError("epochs and batch_size must be positive")
    paths, _ = load_manifest(manifest_path)
    selected_sources = {"elliptic"} if train_sources is None else {s.lower() for s in train_sources}
    if not selected_sources or not selected_sources.issubset(TRAIN_SOURCES):
        raise ValueError(f"train_sources must be a non-empty subset of {sorted(TRAIN_SOURCES)}")
    manifest_sources = {_meta_string(load_snapshot(path)["source"]) for path in paths}
    missing_sources = selected_sources.difference(manifest_sources)
    if missing_sources:
        raise ValueError(f"requested training sources absent from manifest: {sorted(missing_sources)}")
    sources_with_train_rows = set()
    for path in paths:
        data = load_snapshot(path)
        source = _meta_string(data["source"])
        if source in selected_sources and (data["train_mask"] & (data["y"] >= 0)).any():
            sources_with_train_rows.add(source)
    no_train_rows = selected_sources.difference(sources_with_train_rows)
    if no_train_rows:
        raise ValueError(f"requested sources have no labeled training nodes: {sorted(no_train_rows)}")
    validation_sources = set()
    test_sources = set()
    for path in paths:
        data = load_snapshot(path)
        source = _meta_string(data["source"])
        if source in TRAIN_SOURCES and (data["val_mask"] & (data["y"] >= 0)).any():
            validation_sources.add(source)
        if source in TRAIN_SOURCES | HELDOUT_SOURCES and (data["test_mask"] & (data["y"] >= 0)).any():
            test_sources.add(source)
    if not validation_sources:
        raise ValueError("no labeled validation nodes in the fixed training-source cohort")
    seed_everything(seed)
    world_size = int(os.environ.get("WORLD_SIZE", "1"))
    rank = int(os.environ.get("RANK", "0"))
    local_rank = int(os.environ.get("LOCAL_RANK", str(rank)))
    if world_size > 1 and not dist.is_initialized():
        backend = "nccl" if torch.cuda.is_available() else "gloo"
        if backend == "gloo" and sys.platform == "win32":
            # Windows CPU wheels may omit libuv; PyTorch's env:// TCPStore
            # honors this switch when constructing the Gloo rendezvous store.
            os.environ["USE_LIBUV"] = "0"
        dist.init_process_group(backend=backend, init_method="env://")
    if world_size > 1 and not dist.is_initialized():
        raise RuntimeError("distributed process group failed to initialize")
    if torch.cuda.is_available() and world_size > 1:
        if world_size != 2:
            raise ValueError("CUDA DDP is supported with exactly two ranks")
        torch.cuda.set_device(local_rank)
        device = torch.device("cuda", local_rank)
    else:
        device = torch.device("cpu")
    mean, scale, scaler_nodes = fit_train_scaler(paths, selected_sources)
    class_weights = fit_class_weights(paths, selected_sources).to(device)
    selected_labels = set()
    for path in paths:
        data = load_snapshot(path)
        if _meta_string(data["source"]) in selected_sources:
            labels = data["y"][data["train_mask"]]
            selected_labels.update(labels[labels >= 0].tolist())
    if selected_labels != {0, 1}:
        raise ValueError(
            f"requested training sources must provide both classes 0 and 1; got {sorted(selected_labels)}"
        )
    first = None
    for snapshot_path in paths:
        candidate = load_snapshot(snapshot_path)
        if _meta_string(candidate["source"]) in selected_sources:
            first = candidate
            break
    if first is None:
        raise ValueError("manifest has no snapshots from allowed training sources")
    input_size = first["x"].shape[1]
    model: torch.nn.Module = GraphSAGE(input_size, hidden_channels).to(device)
    initial_parameters = [p.detach().cpu().clone() for p in model.parameters()]
    if world_size > 1:
        model = DistributedDataParallel(
            model,
            device_ids=[local_rank] if device.type == "cuda" else None,
        )
    base_model = model.module if isinstance(model, DistributedDataParallel) else model
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    loss_fn = torch.nn.CrossEntropyLoss(weight=class_weights)
    local_steps = 0
    best_score = -1.0
    best_threshold = 0.5
    best_state: dict[str, torch.Tensor] | None = None
    best_val: dict[str, Any] = {}

    train_paths = [p for p in paths if _meta_string(load_snapshot(p)["source"]) in selected_sources]
    for epoch in range(epochs):
        model.train()
        for path in train_paths:
            data = load_snapshot(path)
            eligible = torch.nonzero(
                data["train_mask"] & (data["y"] >= 0), as_tuple=False
            ).flatten()
            if eligible.numel() == 0:
                continue
            generator = torch.Generator().manual_seed(seed + epoch)
            shuffled = eligible[torch.randperm(eligible.numel(), generator=generator)]
            per_rank = max(batch_size, int(np.ceil(shuffled.numel() / world_size / batch_size)) * batch_size)
            needed = per_rank * world_size
            if shuffled.numel() < needed:
                shuffled = torch.cat([shuffled, shuffled.repeat((needed - len(shuffled) + len(shuffled) - 1) // len(shuffled))[: needed - len(shuffled)]])
            local = shuffled[rank * per_rank : (rank + 1) * per_rank]
            x = ((data["x"] - mean) / scale).to(device)
            edge_index = data["edge_index"].to(device)
            labels = data["y"].to(device)
            for batch_start in range(0, local.numel(), batch_size):
                nodes = local[batch_start : batch_start + batch_size].to(device)
                optimizer.zero_grad(set_to_none=True)
                logits = model(x, edge_index)
                loss = loss_fn(logits[nodes], labels[nodes])
                loss.backward()
                optimizer.step()
                local_steps += 1
        records = _distributed_predictions(
            model, paths, mean, scale, device, "val_mask", rank, world_size,
            # Keep one shared validation cohort across all source-selection runs.
            sources=validation_sources,
        )
        if rank == 0:
            val_y = np.concatenate([r["y"] for r in records]) if records else np.empty(0, dtype=np.int64)
            val_p = np.concatenate([r["p"] for r in records]) if records else np.empty(0)
            if val_y.size:
                threshold, score = select_threshold(val_y, val_p)
                val = _metrics_by_key(records, threshold)
                if score > best_score:
                    best_score = score
                    best_threshold = threshold
                    best_val = val
                    best_state = {k: v.detach().cpu().clone() for k, v in base_model.state_dict().items()}
        if world_size > 1:
            state = [
                {"score": best_score, "threshold": best_threshold, "val": best_val,
                 "model": best_state}
                if rank == 0 else None
            ]
            dist.broadcast_object_list(state, src=0)
            best_score = state[0]["score"]
            best_threshold = state[0]["threshold"]
            best_val = state[0]["val"]
            best_state = state[0]["model"]
    if best_state is None:
        raise ValueError("no labeled validation nodes in the allowed training sources")
    base_model.load_state_dict(best_state)
    changed = any(
        not torch.equal(before, after.detach().cpu())
        for before, after in zip(initial_parameters, base_model.parameters())
    )
    local_execution = {
        "rank": rank,
        "device": str(device),
        "optimization_steps": local_steps,
    }
    if world_size > 1:
        rank_execution: list[dict[str, Any] | None] = [None] * world_size
        dist.all_gather_object(rank_execution, local_execution)
    else:
        rank_execution = [local_execution]
    if smoke_assert_ddp and world_size > 1:
        if any(item["optimization_steps"] < 1 for item in rank_execution if item is not None):
            raise AssertionError(f"every DDP rank must optimize; got ranks={rank_execution}")
        changes = [None] * world_size
        dist.all_gather_object(changes, bool(changed))
        if not all(changes):
            raise AssertionError(f"every DDP rank must update parameters; got {changes}")
    result = None
    test_records = _distributed_predictions(
        model, paths, mean, scale, device, "test_mask", rank, world_size,
        sources=test_sources,
    )
    if rank == 0:
        test_metrics = _metrics_by_key(test_records, best_threshold)
        bitcoin = [r for r in test_records if r["chain"] in {"bitcoin", "btc"}]
        result = {
            "seed": seed,
            "model": "two_layer_mean_graphsage",
            "selection": {"metric": "validation_f1", "threshold": best_threshold, "score": best_score},
            "validation": best_val,
            "test": test_metrics,
            "bitcoin_only": _metrics_by_key(bitcoin, best_threshold),
            "optional_ethereum_comparisons": {
                key: value for key, value in test_metrics.items()
                if "ethereum" in key or "eth" in key
            },
            "training": {
                "epochs": epochs, "batch_size": batch_size,
                "optimizer": "Adam", "learning_rate": learning_rate,
                "train_sources": sorted(selected_sources),
                "scaler_train_nodes": scaler_nodes,
                "train_class_weights": class_weights.cpu().tolist(),
                "feature_mean": mean.tolist(), "feature_scale": scale.tolist(),
                "rank_execution": rank_execution,
            },
            "provenance": {
                "manifest": str(Path(manifest_path).resolve()),
                "snapshots": [str(p) for p in paths],
                "snapshot_sources": sorted({_meta_string(load_snapshot(p)["source"]) for p in paths}),
                "torch_version": str(torch.__version__),
                "cuda_version": torch.version.cuda,
                "cuda_available": torch.cuda.is_available(),
                "rank_execution": rank_execution,
            },
            "evaluation_cohorts": {
                "validation_sources": sorted(validation_sources),
                "test_sources": sorted(test_sources),
                "threshold_selection": "validation masks only; shared cohort for every train-source configuration",
            },
        }
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        torch.save({
            "model_state_dict": best_state,
            "input_size": input_size,
            "hidden_channels": hidden_channels,
            "threshold": best_threshold,
            "feature_mean": mean,
            "feature_scale": scale,
            "seed": seed,
            "provenance": result["provenance"],
            "rank_execution": rank_execution,
            "torch_version": str(torch.__version__),
            "cuda_version": torch.version.cuda,
        }, out / "gnn_checkpoint.pt")
        (out / "model_eval.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if world_size > 1:
        dist.barrier()
        dist.destroy_process_group()
    return result
