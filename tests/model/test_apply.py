import numpy as np
import pandas as pd
import torch

from src.model.apply import (
    _RGCN,
    _eth_graph_features,
    _load_checkpoint,
    _tron_scores,
    score_wallets,
)


def test_checkpoint_architecture_loads_synthetic_cpu_weights(tmp_path):
    model = _RGCN()
    checkpoint = {
        "model_state_dict": model.state_dict(),
        "threshold": 0.5,
        "feature_mean": np.zeros((1, 16), dtype=np.float32),
        "feature_std": np.ones((1, 16), dtype=np.float32),
        "seed": 42,
    }
    path = tmp_path / "weights.pt"
    torch.save(checkpoint, path)
    loaded = _load_checkpoint(path)
    restored = _RGCN().cpu()
    restored.load_state_dict(loaded["model_state_dict"], strict=True)
    assert restored.a.w.shape == (81, 16, 32)


def test_eth_features_preserve_notebook_order_roles_and_reverse_relations():
    tx = pd.DataFrame(
        [
            ("ethereum", "a", "b", 2.0, "ETH", "native"),
            ("ethereum", "b", "c", 3.0, "ETH", "native"),
            ("ethereum", "c", "token-only", 99.0, "USDC", "token"),
            ("ethereum", "nft-only", "c", 1.0, "NFT", "nft"),
            ("ethereum", "self-only", "self-only", 5.0, "ETH", "native"),
        ],
        columns=["chain", "from_addr", "to_addr", "amount", "asset", "kind"],
    )
    x, src, dst, rel, nodes = _eth_graph_features(tx, {"a": "account", "b": "exchange"})
    assert nodes == ["a", "b", "c"]
    assert x.shape == (3, 16)
    assert np.allclose(x[0, :4], [np.log1p(1), 0, np.log1p(2), 0])
    assert x[0, 7 + 1] == 1 and x[1, 7 + 2] == 1 and x[2, 7] == 1
    assert rel.tolist() == [1 * 9 + 2, 2 * 9 + 0, 2 * 9 + 1, 0 * 9 + 2]
    assert src.tolist() == [0, 1, 1, 2] and dst.tolist() == [1, 2, 0, 1]


def test_wallet_scores_are_bounded_unique_and_eth_address_lowercase():
    tx = pd.DataFrame(
        [
            (
                "ethereum",
                "0xAa",
                "0xBb",
                pd.Timestamp("2025-01-01", tz="UTC"),
                1.0,
                "h1",
                "ETH",
                "native",
            ),
            (
                "tron",
                "t1",
                "t2",
                pd.Timestamp("2025-01-01", tz="UTC"),
                1.0,
                "t1hash",
                "TRX",
                "native",
            ),
        ],
        columns=[
            "chain",
            "from_addr",
            "to_addr",
            "ts_utc",
            "amount",
            "tx_hash",
            "asset",
            "kind",
        ],
    )
    model = _RGCN()
    checkpoint = {
        "model_state_dict": model.state_dict(),
        "threshold": 0.5,
        "feature_mean": np.zeros((1, 16), dtype=np.float32),
        "feature_std": np.ones((1, 16), dtype=np.float32),
        "seed": 42,
    }
    bad = pd.DataFrame(
        [("tron", "listed", "OFAC SDN current")], columns=["chain", "wallet", "source"]
    )
    scores = score_wallets(tx, bad, {}, checkpoint)
    assert scores[["wallet", "chain"]].duplicated().sum() == 0
    assert scores.risk_score.between(0, 100).all()
    assert "0xaa" in scores.wallet.tolist()


def test_historical_only_anchor_is_separate_from_current_anchor():
    tx = pd.DataFrame(
        [
            (
                "tron",
                "source",
                "past",
                pd.Timestamp("2024-12-31 23:59:00", tz="UTC"),
                1,
                "h0",
                "TRX",
                None,
                "native",
            ),
            (
                "tron",
                "past",
                "other",
                pd.Timestamp("2025-01-01", tz="UTC"),
                1,
                "h1",
                "TRX",
                None,
                "native",
            ),
            (
                "tron",
                "listed",
                "neighbor",
                pd.Timestamp("2025-01-02", tz="UTC"),
                1,
                "h2",
                "TRX",
                None,
                "native",
            ),
        ],
        columns=[
            "chain",
            "from_addr",
            "to_addr",
            "ts_utc",
            "amount",
            "tx_hash",
            "asset",
            "token_contract",
            "kind",
        ],
    )
    bad = pd.DataFrame(
        [
            (
                "tron",
                "past",
                "OFAC notice 2022-01-01 historical notice only; absent from current SDN",
            ),
            ("tron", "listed", "OFAC SDN current"),
        ],
        columns=["chain", "wallet", "source"],
    )
    scores = _tron_scores(tx, bad).set_index("wallet")
    assert scores.loc["past", "risk_score"] == 75
    assert "historical-only" in scores.loc["past", "reason"]
    assert "fast FIFO movement" in scores.loc["past", "reason"]
    assert scores.loc["listed", "risk_score"] == 100


def test_fifo_keeps_native_and_contractless_token_lots_separate():
    from src.model.apply import _fifo_fast_holds

    tx = pd.DataFrame(
        [
            (
                "wallet",
                "payer",
                pd.Timestamp("2025-01-01", tz="UTC"),
                1,
                "USDC",
                None,
                "native",
            ),
            (
                "wallet",
                "payee",
                pd.Timestamp("2025-01-01 00:01", tz="UTC"),
                1,
                "USDC",
                None,
                "token",
            ),
        ],
        columns=[
            "from_addr",
            "to_addr",
            "ts_utc",
            "amount",
            "asset",
            "token_contract",
            "kind",
        ],
    )
    assert "wallet" not in _fifo_fast_holds(tx)
