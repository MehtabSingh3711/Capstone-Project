from __future__ import annotations

from collections import defaultdict
import math
from pathlib import Path
from typing import Iterable

import pandas as pd
import torch

FEATURE_NAMES = ("log_in_degree", "log_out_degree", "log_total_degree")


def normalize_labels(values: Iterable[object]) -> list[int]:
    """Map Elliptic++ (illicit/licit/unknown) and binary labels to 1/0/-1."""
    result = []
    for value in values:
        label = str(value).strip().lower()
        if label in {"1", "illicit", "bad", "fraud"}:
            result.append(1)
        elif label in {"0", "2", "licit", "good", "benign"}:
            result.append(0)
        elif label in {"-1", "3", "?", "unknown", "unlabeled"}:
            result.append(-1)
        else:
            raise ValueError(f"unrecognized label: {value!r}")
    return result


def _validate_edges(edges: pd.DataFrame) -> pd.DataFrame:
    required = {"from_addr", "to_addr", "time_step"}
    if not required.issubset(edges.columns):
        raise ValueError(f"edges require columns {sorted(required)}")
    frame = edges.loc[:, ["from_addr", "to_addr", "time_step"]].copy()
    frame["from_addr"] = frame["from_addr"].astype("string").str.strip()
    frame["to_addr"] = frame["to_addr"].astype("string").str.strip()
    raw_time = frame["time_step"].astype("string").str.strip()
    numeric_time = pd.to_numeric(raw_time, errors="coerce")
    if numeric_time.notna().all():
        frame["time_step"] = numeric_time
    else:
        timezone_suffix = raw_time.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", case=False, regex=True, na=False)
        parsed = pd.to_datetime(raw_time, utc=True, errors="coerce")
        if not timezone_suffix.all() or parsed.isna().any():
            raise ValueError("time_step must be integer periods or timezone-aware timestamps")
        frame["time_step"] = parsed.map(lambda timestamp: int(timestamp.timestamp()))
    if frame[["from_addr", "to_addr", "time_step"]].isna().any().any() or frame["from_addr"].eq("").any() or frame["to_addr"].eq("").any():
        raise ValueError("edges contain empty wallet or invalid time_step")
    if not torch.isfinite(torch.tensor(frame["time_step"].to_numpy(dtype="float64"))).all():
        raise ValueError("time_step must be finite")
    if (frame["time_step"] < 0).any() or (frame["time_step"] % 1 != 0).any():
        raise ValueError("time_step must be a non-negative integer")
    frame["time_step"] = frame["time_step"].astype("int64")
    return frame.drop_duplicates().sort_values(["time_step", "from_addr", "to_addr"], kind="stable")


def iter_snapshots(edges: pd.DataFrame, labels: pd.DataFrame, source: str, chain: str):
    """Build causal per-step snapshots; score only first-seen wallet cohorts."""
    if not {"wallet", "label"}.issubset(labels.columns):
        raise ValueError("labels require columns wallet,label")
    edge_frame = _validate_edges(edges)
    label_columns = ["wallet", "label"] + (["time_step"] if "time_step" in labels.columns else [])
    label_frame = labels.loc[:, label_columns].copy()
    label_frame["wallet"] = label_frame["wallet"].astype("string").str.strip()
    if label_frame["wallet"].isna().any() or label_frame["wallet"].eq("").any():
        raise ValueError("labels contain an empty wallet")
    if label_frame["wallet"].duplicated().any():
        raise ValueError("labels contain duplicate wallets")
    label_frame["label"] = normalize_labels(label_frame["label"].tolist())
    y_by_wallet = dict(zip(label_frame["wallet"].tolist(), label_frame["label"].tolist()))

    first_seen = {}
    for row in edge_frame.itertuples(index=False):
        first_seen[row.from_addr] = min(first_seen.get(row.from_addr, row.time_step), row.time_step)
        first_seen[row.to_addr] = min(first_seen.get(row.to_addr, row.time_step), row.time_step)
    if "time_step" in label_frame:
        label_times = pd.to_numeric(label_frame["time_step"], errors="coerce")
        invalid_time = label_frame["time_step"].notna() & label_times.isna()
        if invalid_time.any():
            raise ValueError("label time_step must be a non-negative integer")
        for wallet, label_time in zip(label_frame["wallet"].tolist(), label_times.tolist()):
            if pd.notna(label_time):
                if label_time < 0 or label_time % 1 != 0:
                    raise ValueError("label time_step must be a non-negative integer")
                first_seen[wallet] = min(first_seen.get(wallet, int(label_time)), int(label_time))
    for wallet in y_by_wallet:
        first_seen.setdefault(wallet, 0)
    steps = sorted(set(edge_frame["time_step"].tolist()) | {first_seen[w] for w in y_by_wallet})
    if not steps:
        steps = [0]
    n = len(steps)
    if n >= 3:
        n_train = max(1, int(n * 0.70))
        n_val = max(1, int(n * 0.15))
        n_train = min(n_train, n - 2)
        n_val = min(n_val, n - n_train - 1)
    elif n == 2:
        n_train, n_val = 1, 0
    else:
        n_train, n_val = 1, 0
    cohort = {step: ("train" if i < n_train else "val" if i < n_train + n_val else "test") for i, step in enumerate(steps)}

    wallets_by_step = defaultdict(list)
    for wallet, first in first_seen.items():
        wallets_by_step[first].append(wallet)
    by_step = {int(step): group for step, group in edge_frame.groupby("time_step", sort=False)}
    for step in steps:
        step_edges = by_step.get(step, edge_frame.iloc[0:0])
        pairs = {(r.from_addr, r.to_addr) for r in step_edges.itertuples(index=False) if r.from_addr != r.to_addr}
        active = {wallet for pair in pairs for wallet in pair}
        active.update(wallets_by_step.get(step, ()))
        visible = sorted(active)
        local_index = {wallet: i for i, wallet in enumerate(visible)}
        in_neighbors, out_neighbors = defaultdict(set), defaultdict(set)
        message_pairs = set()
        for src, dst in pairs:
            out_neighbors[src].add(dst)
            in_neighbors[dst].add(src)
            message_pairs.add((src, dst))
            message_pairs.add((dst, src))
        edge_ids = [[], []]
        for src, dst in sorted(message_pairs):
            edge_ids[0].append(local_index[src])
            edge_ids[1].append(local_index[dst])
        features = [[math.log1p(len(in_neighbors[w])), math.log1p(len(out_neighbors[w])), math.log1p(len(in_neighbors[w] | out_neighbors[w]))] for w in visible]
        y = [y_by_wallet.get(w, -1) for w in visible]
        score_role = cohort[step]
        masks = {name: [False] * len(visible) for name in ("train", "val", "test")}
        for i, wallet in enumerate(visible):
            if first_seen[wallet] == step and y[i] >= 0:
                masks[score_role][i] = True
        yield {
            "x": torch.tensor(features, dtype=torch.float32).reshape(len(visible), 3),
            "edge_index": torch.tensor(edge_ids, dtype=torch.long).reshape(2, -1),
            "y": torch.tensor(y, dtype=torch.long),
            "train_mask": torch.tensor(masks["train"], dtype=torch.bool),
            "val_mask": torch.tensor(masks["val"], dtype=torch.bool),
            "test_mask": torch.tensor(masks["test"], dtype=torch.bool),
            "chain": chain, "source": source, "time_step": int(step), "wallets": visible,
        }


def build_snapshots(edges: pd.DataFrame, labels: pd.DataFrame, source: str, chain: str) -> list[dict]:
    """Convenience list wrapper for small synthetic inputs and callers."""
    return list(iter_snapshots(edges, labels, source, chain))



def _normalized_name(value: object) -> str:
    return "".join(ch for ch in str(value).casefold() if ch.isalnum())


def _column(columns, aliases, required=True):
    by_name = {_normalized_name(name): name for name in columns}
    for alias in aliases:
        if _normalized_name(alias) in by_name:
            return by_name[_normalized_name(alias)]
    if required:
        raise ValueError(f"missing required column; expected one of {aliases}")
    return None


def _read_selected(path: Path, selectors: dict[str, tuple[str, ...]], limit: int | None = None) -> pd.DataFrame:
    header = pd.read_csv(path, nrows=0)
    selected = {key: _column(header.columns, aliases, required=(key != "time_step")) for key, aliases in selectors.items()}
    selected = {key: value for key, value in selected.items() if value is not None}
    if limit == 0:
        return pd.DataFrame(columns=selected.keys())
    chunks = []
    total = 0
    for chunk in pd.read_csv(path, usecols=list(dict.fromkeys(selected.values())), dtype="string", chunksize=100_000, low_memory=False):
        chunk = chunk.rename(columns={actual: key for key, actual in selected.items()})
        if limit is not None and total + len(chunk) > limit:
            raise ValueError(f"{path.name} exceeds the row limit {limit}; increase --max-edges")
        if len(chunk):
            chunks.append(chunk)
            total += len(chunk)
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=selected.keys())


def _locate_csv(root: Path, stem: str) -> Path:
    normalized_stem = Path(stem).stem.casefold()
    aliases = {"addrtx": {"addrtx", "addrtx_edgelist"}, "txaddr": {"txaddr", "txaddr_edgelist"}}
    expected = aliases.get(normalized_stem, {normalized_stem})
    matches = [p for p in root.rglob("*.csv") if p.stem.casefold() in expected]
    if len(matches) != 1:
        raise FileNotFoundError(f"expected exactly one {stem}.csv below {root}; found {len(matches)}")
    return matches[0]


def load_elliptic(data_dir: str | Path, max_edges: int = 4_000_000, max_pairs_per_tx: int = 25_000) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Stream the five Elliptic++ tables into a bounded address-edge sample."""
    if max_edges < 1:
        raise ValueError("max_edges must be positive")
    if max_pairs_per_tx < 1:
        raise ValueError("max_pairs_per_tx must be positive")
    root = Path(data_dir)
    files = {name: _locate_csv(root, f"{name}.csv") for name in ("wallets_features", "wallets_classes", "AddrTx", "TxAddr", "txs_features")}
    wallet_meta = _read_selected(files["wallets_features"], {
        "wallet": ("address", "wallet", "node"), "time_step": ("Time step", "time_step", "step")})
    labels = _read_selected(files["wallets_classes"], {
        "wallet": ("address", "wallet", "node"), "label": ("class", "label", "target")})
    labels["label"] = normalize_labels(labels["label"].tolist())
    conflicts = labels.groupby("wallet", dropna=False)["label"].nunique(dropna=False)
    if (conflicts > 1).any():
        raise ValueError("wallets_classes contains conflicting duplicate labels")
    labels = labels.drop_duplicates("wallet", keep="first")
    if not wallet_meta.empty and "time_step" in wallet_meta:
        meta = wallet_meta.dropna(subset=["wallet"]).copy()
        meta["time_step"] = pd.to_numeric(meta["time_step"], errors="coerce")
        if meta["time_step"].isna().any() or (meta["time_step"] < 0).any() or (meta["time_step"] % 1 != 0).any():
            raise ValueError("wallets_features Time step must contain non-negative integers")
        meta = meta.groupby("wallet", as_index=False)["time_step"].min()
        labels = labels.merge(meta[["wallet", "time_step"]], on="wallet", how="left", validate="one_to_one")
    else:
        labels["time_step"] = pd.NA

    inputs = _read_selected(files["AddrTx"], {"wallet": ("input_address", "address", "wallet"), "tx": ("txId", "tx_id", "transaction_id")}, max_edges)
    outputs = _read_selected(files["TxAddr"], {"tx": ("txId", "tx_id", "transaction_id"), "wallet": ("output_address", "address", "wallet")}, max_edges)
    tx_features = _read_selected(files["txs_features"], {"tx": ("txId", "tx_id", "transaction_id"), "time_step": ("Time step", "time_step", "step")}, max_edges)
    tx_features["time_step"] = pd.to_numeric(tx_features["time_step"], errors="coerce")
    if tx_features["time_step"].isna().any() or (tx_features["time_step"] < 0).any() or (tx_features["time_step"] % 1 != 0).any():
        raise ValueError("txs_features Time step must contain non-negative integers")
    senders, receivers = defaultdict(list), defaultdict(list)
    for row in inputs.itertuples(index=False):
        senders[str(row.tx)].append(str(row.wallet))
    for row in outputs.itertuples(index=False):
        receivers[str(row.tx)].append(str(row.wallet))
    time_conflicts = tx_features.groupby("tx")["time_step"].nunique(dropna=False)
    if (time_conflicts > 1).any():
        raise ValueError("txs_features contains conflicting duplicate transaction times")
    times = dict(zip(tx_features["tx"].astype(str), tx_features["time_step"].astype(int)))
    unmatched = (set(senders) & set(receivers)) - set(times)
    if unmatched:
        raise ValueError(f"{len(unmatched)} transactions with input/output wallets lack time_step")
    pairs = []
    seen_txs = set()
    for tx in sorted(set(senders) & set(receivers) & set(times)):
        if tx in seen_txs:
            continue
        seen_txs.add(tx)
        tx_senders, tx_receivers = sorted(set(senders[tx])), sorted(set(receivers[tx]))
        expansion = len(tx_senders) * len(tx_receivers)
        if expansion > max_pairs_per_tx:
            raise ValueError(f"transaction {tx} expansion exceeds --max-pairs-per-tx={max_pairs_per_tx}")
        if len(pairs) + expansion > max_edges:
            raise ValueError(f"edge expansion exceeds --max-edges={max_edges}")
        for src in tx_senders:
            for dst in tx_receivers:
                pairs.append((src, dst, times[tx]))
    edges = pd.DataFrame(pairs, columns=["from_addr", "to_addr", "time_step"])
    return edges, labels


def load_common_csv(edges_path: str | Path, labels_path: str | Path, max_edges: int = 4_000_000) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load supplemental edge/label CSVs using the shared documented schema."""
    edge_frame = _read_selected(Path(edges_path), {
        "from_addr": ("from_addr",), "to_addr": ("to_addr",), "time_step": ("time_step",)}, max_edges)
    label_frame = _read_selected(Path(labels_path), {"wallet": ("wallet",), "label": ("label",)})
    edge_frame["from_addr"] = edge_frame["from_addr"].astype("string").str.strip().str.lower()
    edge_frame["to_addr"] = edge_frame["to_addr"].astype("string").str.strip().str.lower()
    label_frame["wallet"] = label_frame["wallet"].astype("string").str.strip().str.lower()
    if label_frame["wallet"].isna().any() or label_frame["wallet"].eq("").any():
        raise ValueError("supplemental labels contain an empty wallet")
    if edge_frame[["from_addr", "to_addr"]].isna().any().any() or edge_frame["from_addr"].eq("").any() or edge_frame["to_addr"].eq("").any():
        raise ValueError("supplemental edges contain an empty wallet")
    label_frame["label"] = normalize_labels(label_frame["label"].tolist())
    conflicts = label_frame.groupby("wallet", dropna=False)["label"].nunique(dropna=False)
    if (conflicts > 1).any():
        raise ValueError("supplemental labels contain conflicting duplicate wallets")
    label_frame = label_frame.drop_duplicates("wallet", keep="first")
    observed = set(edge_frame["from_addr"].dropna()) | set(edge_frame["to_addr"].dropna())
    supervised = label_frame.loc[label_frame["label"] >= 0, "wallet"]
    missing_supervision = set(supervised) - observed
    if missing_supervision:
        raise ValueError(f"{len(missing_supervision)} supervised Ethereum labels have no edge observation")
    label_frame = label_frame.loc[label_frame["wallet"].isin(observed)].reset_index(drop=True)
    return edge_frame, label_frame
