"""Apply the frozen XBlock Ethereum RGCN and transparent TRON rules."""

from __future__ import annotations

import json
from pathlib import Path
from collections import deque

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch
from torch import nn

from src.config import (
    EXPORTS_DIR,
    KNOWN_BAD_DATA_DIR,
    METRICS_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
)
from src.ingest.normalize import normalize_ethereum, normalize_tron
from src.schema import TRANSACTION_COLUMNS

SEED = 42
ROLE_NAMES = [
    "untyped",
    "account",
    "exchange",
    "token-contract",
    "gaming-tokens",
    "ico-wallets",
    "wallet-app",
    "cold-wallet",
    "gambling-accounts",
]
ROLE_ALIASES = {
    "gaming": "gaming-tokens",
    "gambling": "gambling-accounts",
    "token contract": "token-contract",
    "token_contract": "token-contract",
    "wallet app": "wallet-app",
    "ico wallet": "ico-wallets",
    "cold wallet": "cold-wallet",
}
CHECKPOINT = (
    PROCESSED_DATA_DIR
    / "xblock-rgcn-final/xblock_phishing_results/xblock_rgcn_checkpoint.pt"
)
FEATURE_NAMES = [
    "log1p_sent_count",
    "log1p_received_count",
    "log1p_sent_amount",
    "log1p_received_amount",
    "log1p_unique_in_degree",
    "log1p_unique_out_degree",
    "log1p_pagerank_times_n",
]


class _Layer(nn.Module):
    def __init__(self, width_in: int, width_out: int):
        super().__init__()
        self.w = nn.Parameter(torch.empty(81, width_in, width_out))
        self.selfw = nn.Linear(width_in, width_out)

    def forward(
        self, x: torch.Tensor, src: torch.Tensor, dst: torch.Tensor, rel: torch.Tensor
    ) -> torch.Tensor:
        out = self.selfw(x)
        for relation in torch.unique(rel):
            mask = rel == relation
            u, v = src[mask], dst[mask]
            msg = torch.zeros_like(out)
            msg.index_add_(0, v, x[u] @ self.w[int(relation)])
            degree = torch.zeros(len(x), dtype=x.dtype, device=x.device)
            degree.index_add_(0, v, torch.ones(len(v), dtype=x.dtype, device=x.device))
            out = out + msg / degree.clamp_min(1).unsqueeze(1)
        return out


class _RGCN(nn.Module):
    def __init__(self):
        super().__init__()
        self.a = _Layer(16, 32)
        self.b = _Layer(32, 32)
        self.drop = nn.Dropout(0.2)
        self.head = nn.Linear(32, 1)

    def forward(
        self, x: torch.Tensor, src: torch.Tensor, dst: torch.Tensor, rel: torch.Tensor
    ) -> torch.Tensor:
        return self.head(
            torch.relu(
                self.b(self.drop(torch.relu(self.a(x, src, dst, rel))), src, dst, rel)
            )
        ).squeeze(-1)


def _load_checkpoint(path: Path = CHECKPOINT) -> dict:
    """Load this verified NumPy-bearing checkpoint with weights-only unpickling."""
    import numpy as np

    safe = [
        np._core.multiarray._reconstruct,
        np.ndarray,
        np.dtype,
        np.dtypes.Float32DType,
    ]
    torch.serialization.add_safe_globals(safe)
    data = torch.load(path, map_location="cpu", weights_only=True)
    required = {"model_state_dict", "threshold", "feature_mean", "feature_std", "seed"}
    if not required.issubset(data):
        raise ValueError("checkpoint is missing required inference metadata")
    if int(data["seed"]) != SEED:
        raise ValueError("checkpoint seed is not the expected deterministic seed 42")
    return data


def _role_map(path: Path) -> dict[str, str]:
    roles = pd.read_csv(path, usecols=["address", "account_type"])
    result = {}
    for address, kind in roles.itertuples(index=False, name=None):
        role = ROLE_ALIASES.get(str(kind).strip().lower(), str(kind).strip().lower())
        if role in ROLE_NAMES[1:]:
            result[str(address).strip().lower()] = role
    return result


def _eth_graph_features(
    tx: pd.DataFrame, role_map: dict[str, str]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Notebook-parity features and bidirectional source-role→target-role edges."""
    rows = tx.loc[
        (tx.chain == "ethereum")
        & (tx.kind.astype(str).str.lower() == "native")
        & (tx.asset.astype(str).str.upper() == "ETH")
        & tx.to_addr.notna()
        & (tx.from_addr != tx.to_addr),
        ["from_addr", "to_addr", "amount"],
    ]
    nodes = sorted(set(rows.from_addr.astype(str)) | set(rows.to_addr.astype(str)))
    ids = {node: i for i, node in enumerate(nodes)}
    src = np.fromiter(
        (ids[x] for x in rows.from_addr.astype(str)), dtype=np.int64, count=len(rows)
    )
    dst = np.fromiter(
        (ids[x] for x in rows.to_addr.astype(str)), dtype=np.int64, count=len(rows)
    )
    amount = pd.to_numeric(rows.amount, errors="coerce").to_numpy(
        dtype=np.float64, na_value=np.nan
    )
    amount[~np.isfinite(amount) | (amount < 0)] = 0.0
    n = len(nodes)
    sent_count = np.bincount(src, minlength=n)
    received_count = np.bincount(dst, minlength=n)
    sent_amount = np.bincount(src, weights=amount, minlength=n)
    received_amount = np.bincount(dst, weights=amount, minlength=n)
    adj = sp.coo_matrix((np.ones(len(src)), (src, dst)), shape=(n, n)).tocsr()
    adj.data[:] = 1
    out_degree = np.asarray(adj.sum(axis=1)).ravel()
    in_degree = np.asarray(adj.sum(axis=0)).ravel()
    trans = (
        sp.diags(
            np.divide(
                1, out_degree, out=np.zeros_like(out_degree), where=out_degree > 0
            )
        )
        @ adj
    )
    pr = np.full(n, 1 / max(1, n))
    dangling = out_degree == 0
    for _ in range(25):
        pr = 0.15 / max(1, n) + 0.85 * (
            np.asarray(trans.T @ pr).ravel() + pr[dangling].sum() / max(1, n)
        )
    activity = np.column_stack(
        [
            np.log1p(sent_count),
            np.log1p(received_count),
            np.log1p(sent_amount),
            np.log1p(received_amount),
            np.log1p(in_degree),
            np.log1p(out_degree),
            np.log1p(pr * n),
        ]
    )
    role_ids = np.asarray(
        [ROLE_NAMES.index(role_map.get(w.lower(), "untyped")) for w in nodes],
        dtype=np.int64,
    )
    x = np.column_stack([activity, np.eye(9, dtype=np.float32)[role_ids]]).astype(
        np.float32
    )
    forward = role_ids[src] * 9 + role_ids[dst]
    reverse = role_ids[dst] * 9 + role_ids[src]
    return x, np.r_[src, dst], np.r_[dst, src], np.r_[forward, reverse], nodes


def _predict_eth(
    tx: pd.DataFrame, role_map: dict[str, str], checkpoint: dict
) -> pd.DataFrame:
    x, src, dst, rel, nodes = _eth_graph_features(tx, role_map)
    if not nodes:
        return pd.DataFrame(columns=["wallet", "chain", "risk_score", "reason"])
    model = _RGCN().cpu().eval()
    model.load_state_dict(checkpoint["model_state_dict"], strict=True)
    mean = np.asarray(checkpoint["feature_mean"], dtype=np.float32).reshape(1, -1)
    std = np.asarray(checkpoint["feature_std"], dtype=np.float32).reshape(1, -1)
    if mean.shape != (1, 16) or std.shape != (1, 16):
        raise ValueError("checkpoint feature scaling must have width 16")
    std = np.where(std < 1e-6, 1.0, std)
    with torch.inference_mode():
        p = torch.sigmoid(
            model(
                torch.from_numpy((x - mean) / std),
                torch.from_numpy(src),
                torch.from_numpy(dst),
                torch.from_numpy(rel),
            )
        ).numpy()
    return pd.DataFrame(
        {
            "wallet": nodes,
            "chain": "ethereum",
            "risk_score": p * 100.0,
            "reason": "XBlock Ethereum RGCN uncalibrated score; current role labels and cached-transfer graph context; not generic fraud detection",
        }
    )


def _tron_scores(tx: pd.DataFrame, known_bad: pd.DataFrame) -> pd.DataFrame:
    """Transparent tiered heuristics; proximity/context never imply direct culpability."""
    tron = tx.loc[tx.chain == "tron"].copy()
    wallets = sorted(
        set(tron.from_addr.dropna().astype(str))
        | set(tron.to_addr.dropna().astype(str))
    )
    current = (
        known_bad.loc[
            (known_bad.chain.astype(str).str.lower() == "tron")
            & known_bad.source.astype(str).str.contains(
                "OFAC SDN current", case=False, regex=False
            ),
            "wallet",
        ]
        .astype(str)
        .tolist()
    )
    historical = (
        known_bad.loc[
            (known_bad.chain.astype(str).str.lower() == "tron")
            & ~known_bad.source.astype(str).str.contains(
                "OFAC SDN current", case=False, regex=False
            ),
            "wallet",
        ]
        .astype(str)
        .tolist()
    )
    current_set, historical_set = set(current), set(historical)
    # One multi-source BFS avoids walking the same components once per anchor.
    adjacency: dict[str, set[str]] = {}
    for sender, recipient in tron[["from_addr", "to_addr"]].itertuples(
        index=False, name=None
    ):
        if pd.isna(sender):
            continue
        adjacency.setdefault(str(sender), set())
        if pd.notna(recipient):
            adjacency.setdefault(str(recipient), set())
            if sender != recipient:
                adjacency[str(sender)].add(str(recipient))
                adjacency[str(recipient)].add(str(sender))
    distances = {}
    queue = deque()
    for anchor in current_set:
        if anchor in adjacency:
            distances[anchor] = 0
            queue.append(anchor)
    while queue:
        wallet = queue.popleft()
        if distances[wallet] >= 6:
            continue
        for neighbor in adjacency[wallet]:
            if neighbor not in distances:
                distances[neighbor] = distances[wallet] + 1
                queue.append(neighbor)
    smap = _fifo_fast_holds(tron)
    direct = {}
    for row in tron.itertuples(index=False):
        sender, recipient = row.from_addr, row.to_addr
        if pd.notna(sender) and pd.notna(recipient):
            if recipient in current_set:
                direct.setdefault(str(sender), (row.tx_hash, "outgoing"))
            if sender in current_set:
                direct.setdefault(str(recipient), (row.tx_hash, "incoming"))
    # Scores are fixed evidence tiers, not fitted probabilities.
    out = []
    for wallet in wallets:
        direct_link = direct.get(wallet)
        fast, matched = smap.get(wallet, (False, 0))
        distance = int(distances.get(wallet, 7))
        if wallet in current_set:
            score, reason = (
                100.0,
                "Direct current known-bad list match (anchor); not a model prediction",
            )
        elif direct_link is not None:
            score, reason = (
                90.0,
                f"Direct observed transfer to/from current listed wallet; tx {direct_link[0]}; direction {direct_link[1]}",
            )
        elif wallet in historical_set:
            score, reason = (
                75.0,
                "Direct historical-only known-bad list match; not present in current listed anchors",
            )
        elif distance <= 1:
            score, reason = (
                55.0,
                "One undirected transfer hop from a current listed wallet; proximity is context, not proof",
            )
        elif distance <= 3:
            score, reason = (
                30.0,
                f"Within {distance} undirected transfer hops of a current listed wallet; proximity is context, not proof",
            )
        elif fast and matched:
            score, reason = (
                20.0,
                f"FIFO matched outflows unusually fast (<1 hour average; {matched} matched); contextual rule, no listed-wallet link established",
            )
        else:
            score, reason = (
                0.0,
                "No configured rule evidence observed; not a finding of safety",
            )
        if fast and matched and score < 90:
            reason += "; also fast FIFO movement"
            score = max(score, min(65.0, score + 10.0))
        out.append((wallet, "tron", score, reason))
    return pd.DataFrame(out, columns=["wallet", "chain", "risk_score", "reason"])


def _fifo_fast_holds(tron: pd.DataFrame) -> dict[str, tuple[bool, int]]:
    """Efficient FIFO funding-age calculation for the TRON context rule."""
    from collections import defaultdict, deque
    from decimal import Decimal, InvalidOperation

    events = []
    columns = [
        "from_addr",
        "to_addr",
        "ts_utc",
        "amount",
        "asset",
        "token_contract",
        "kind",
    ]
    source = tron.reindex(columns=columns)
    source["asset"] = source["asset"].fillna("UNKNOWN")
    source["kind"] = source["kind"].fillna("native")
    for position, row in enumerate(source.itertuples(index=False, name=None)):
        sender, recipient, timestamp, raw_amount, asset_name, contract, kind = row
        if (
            pd.isna(sender)
            or pd.isna(recipient)
            or sender == recipient
            or pd.isna(timestamp)
            or str(kind).lower() == "nft"
        ):
            continue
        try:
            amount = Decimal(str(raw_amount))
        except (InvalidOperation, ValueError, TypeError):
            continue
        if not amount.is_finite() or amount <= 0:
            continue
        if pd.notna(contract) and str(contract).strip():
            token = ("contract", "tron", str(contract).strip())
        elif str(kind).strip().lower() == "native":
            token = ("native", str(asset_name).strip().lower())
        else:
            token = ("asset", str(asset_name).strip().lower())
        events.append((timestamp, position, str(sender), str(recipient), token, amount))
    events.sort(key=lambda item: (item[0], item[1]))
    lots = defaultdict(deque)
    holds = defaultdict(list)
    for timestamp, _, sender, recipient, token, amount in events:
        lots[(recipient, token)].append([timestamp, amount])
        queue = lots[(sender, token)]
        remaining = amount
        weighted_age = 0.0
        matched = Decimal(0)
        while remaining > 0 and queue:
            funded_at, available = queue[0]
            used = min(remaining, available)
            weighted_age += (timestamp - funded_at).total_seconds() * float(used)
            matched += used
            remaining -= used
            available -= used
            if available == 0:
                queue.popleft()
            else:
                queue[0][1] = available
        if matched:
            holds[sender].append(weighted_age / float(matched))
    return {
        wallet: (bool(values) and sum(values) / len(values) < 3600, len(values))
        for wallet, values in holds.items()
    }


def load_transactions(raw_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    frames = []
    for chain, normalizer in (
        ("tron", normalize_tron),
        ("ethereum", normalize_ethereum),
    ):
        for path in sorted((raw_dir / chain).glob("*.json")):
            with path.open(encoding="utf-8") as stream:
                frames.append(normalizer(json.load(stream)))
    if not frames:
        raise FileNotFoundError(f"No cached transactions found under {raw_dir}")
    return (
        pd.concat(frames, ignore_index=True)
        .drop_duplicates(subset=TRANSACTION_COLUMNS)
        .reset_index(drop=True)
    )


def score_wallets(
    tx: pd.DataFrame,
    known_bad: pd.DataFrame,
    role_map: dict[str, str],
    checkpoint: dict,
) -> pd.DataFrame:
    result = pd.concat(
        [_predict_eth(tx, role_map, checkpoint), _tron_scores(tx, known_bad)],
        ignore_index=True,
    )
    result.wallet = result.wallet.astype(str)
    result.loc[result.chain == "ethereum", "wallet"] = result.loc[
        result.chain == "ethereum", "wallet"
    ].str.lower()
    current_eth = set(
        known_bad.loc[
            (known_bad.chain.astype(str).str.lower() == "ethereum")
            & known_bad.source.astype(str).str.contains(
                "OFAC SDN current", case=False, regex=False
            ),
            "wallet",
        ]
        .astype(str)
        .str.lower()
    )
    anchor_mask = (result.chain == "ethereum") & result.wallet.isin(current_eth)
    result.loc[anchor_mask, "risk_score"] = 100.0
    result.loc[anchor_mask, "reason"] = (
        "Direct current known-bad list match (anchor); separate from RGCN output"
    )
    result.risk_score = result.risk_score.clip(0, 100).astype(float)
    return (
        result.drop_duplicates(["wallet", "chain"], keep="first")
        .sort_values(["chain", "risk_score", "wallet"], ascending=[True, False, True])
        .reset_index(drop=True)
    )


def main() -> None:
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    torch.use_deterministic_algorithms(True, warn_only=True)
    tx = load_transactions()
    known = pd.read_csv(KNOWN_BAD_DATA_DIR / "known_bad.csv")
    roles = _role_map(
        PROCESSED_DATA_DIR / "kaggle-etherscan-types/etherscan_account_types.csv"
    )
    ckpt = _load_checkpoint()
    scores = score_wallets(tx, known, roles, ckpt)
    eth_threshold = float(ckpt["threshold"]) * 100.0
    # 75 retains only direct observations and historical list matches; weaker
    # proximity/fast-flow context remains available in the scored frame.
    tron_threshold = 75.0
    flagged = scores.loc[
        ((scores.chain == "ethereum") & (scores.risk_score >= eth_threshold))
        | ((scores.chain == "tron") & (scores.risk_score >= tron_threshold))
    ].copy()
    # Keep CSV and Parquet numeric values equivalent across serialization.
    flagged.loc[:, "risk_score"] = flagged.risk_score.round(8)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    flagged[["wallet", "chain", "risk_score", "reason"]].to_csv(
        EXPORTS_DIR / "flagged_wallets.csv", index=False
    )
    flagged[["wallet", "chain", "risk_score", "reason"]].to_parquet(
        EXPORTS_DIR / "flagged_wallets.parquet", index=False
    )
    counts = {}
    for chain in ("tron", "ethereum"):
        observed = set(
            tx.loc[tx.chain == chain, "from_addr"].dropna().astype(str)
        ) | set(tx.loc[(tx.chain == chain) & tx.to_addr.notna(), "to_addr"].astype(str))
        observed = {w.lower() for w in observed} if chain == "ethereum" else observed
        model_eligible = observed
        if chain == "ethereum":
            native_eth = tx.loc[
                (tx.chain == "ethereum")
                & (tx.kind.astype(str).str.lower() == "native")
                & (tx.asset.astype(str).str.upper() == "ETH")
                & tx.to_addr.notna()
                & (tx.from_addr != tx.to_addr)
            ]
            model_eligible = set(native_eth.from_addr.dropna().astype(str)) | set(
                native_eth.to_addr.dropna().astype(str)
            )
            model_eligible = {wallet.lower() for wallet in model_eligible}
        bad = known.loc[known.chain.astype(str).str.lower() == chain]
        current = set(
            bad.loc[
                bad.source.astype(str).str.contains(
                    "OFAC SDN current", case=False, regex=False
                ),
                "wallet",
            ].astype(str)
        )
        historical = set(
            bad.loc[
                ~bad.source.astype(str).str.contains(
                    "OFAC SDN current", case=False, regex=False
                ),
                "wallet",
            ].astype(str)
        )
        if chain == "ethereum":
            current = {w.lower() for w in current}
            historical = {w.lower() for w in historical}
        counts[chain] = {
            "observed_wallets": len(observed),
            "model_eligible_wallets": len(model_eligible),
            "scored_wallets": int((scores.chain == chain).sum()),
            "flagged_wallets": int((flagged.chain == chain).sum()),
            "current_known_bad_overlaps": len(observed & current),
            "historical_only_known_bad_overlaps": len(observed & historical),
            "observed_direct_anchor_flags": int(
                (
                    (flagged.chain == chain)
                    & flagged.reason.str.contains(
                        "Direct current known-bad", case=False
                    )
                ).sum()
            ),
        }
    metrics = {
        "seed": SEED,
        "scoring_thresholds": {
            "ethereum_checkpoint_validation_cutoff_score": eth_threshold,
            "tron_direct_or_historical_rule_score": tron_threshold,
        },
        "known_bad_by_chain": counts,
        "sources": {
            "tron_cached_files": len(list((RAW_DATA_DIR / "tron").glob("*.json"))),
            "ethereum_cached_files": len(
                list((RAW_DATA_DIR / "ethereum").glob("*.json"))
            ),
            "model_checkpoint": str(CHECKPOINT),
            "ethereum_role_csv": "data/processed/kaggle-etherscan-types/etherscan_account_types.csv",
        },
        "source_windows": {
            "tron": {
                "min": str(tx.loc[tx.chain == "tron", "ts_utc"].min()),
                "max": str(tx.loc[tx.chain == "tron", "ts_utc"].max()),
            },
            "ethereum": {
                "min": str(tx.loc[tx.chain == "ethereum", "ts_utc"].min()),
                "max": str(tx.loc[tx.chain == "ethereum", "ts_utc"].max()),
            },
        },
        "rules": {
            "tron": "current direct anchor=100; observed direct transfer=90; historical-only=75; <=1 hop=55; <=3 hops=30; FIFO fast contextual adds 10 capped at 65; fast-only=20; other=0; export threshold 75 retains direct observations and historical-only matches while keeping weaker graph context reviewable in the scored frame",
            "ethereum": "RGCN sigmoid output x 100 (uncalibrated score); validation cutoff is "
            + str(float(ckpt["threshold"])),
        },
        "limits": "ETH score applies an XBlock phishing-trained RGCN only to observed native ETH transfer participants, excluding token/NFT-only activity and self-transfers; current listed anchors override the RGCN only when in that model graph. The model is not a generic fraud classifier and deployment coverage differs from the notebook's enriched bounded samples. TRON rules are transparent heuristics, not probabilities. Known-bad list overlap is not proof of activity or wrongdoing.",
    }
    (METRICS_DIR / "wallet_scoring.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    top = (
        flagged.sort_values("risk_score", ascending=False)
        .groupby("chain", sort=False)
        .head(20)
    )
    lines = [
        "# Wallet scoring review",
        "",
        "Generated from `data/exports/flagged_wallets.csv` by `python -m src.model.apply`.",
        "",
        "Scores are 0–100; Ethereum scores are uncalibrated checkpoint sigmoid outputs scaled by 100 and TRON scores are evidence tiers. The Ethereum model is XBlock phishing-trained, not a generic fraud detector. TRON context rules do not establish wrongdoing.",
        "",
        "## Top flagged wallets by chain",
        "",
        "| Chain | Wallet | Score | Reason |",
        "|---|---|---:|---|",
    ]
    for row in top.itertuples(index=False):
        lines.append(
            f"| {row.chain} | `{row.wallet}` | {row.risk_score:.3f} | {row.reason.replace('|', '/')} |"
        )
    (Path(__file__).resolve().parents[2] / "docs/metrics/top20_review.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(
        f"Scored {len(scores)} wallets; flagged {len(flagged)}; per-chain={flagged.chain.value_counts().to_dict()}"
    )


if __name__ == "__main__":
    main()
