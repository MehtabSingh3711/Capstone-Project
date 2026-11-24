"""Run the cached-data Team A pipeline with bounded, fail-fast stages."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR  # noqa: E402

STAGES = ("signals", "model", "linker")
FLAGGED_COLUMNS = ["wallet", "chain", "risk_score", "reason"]


def _logger(output_dir: Path) -> logging.Logger:
    log_dir = output_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("team_a_pipeline")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(log_dir / "pipeline.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


def _run_stages(data_dir: Path, output_dir: Path, timeout_seconds: float) -> int:
    data_dir = data_dir.resolve()
    output_dir = output_dir.resolve()
    logger = _logger(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pipeline-", dir=output_dir) as staging_name:
        staging_dir = Path(staging_name)
        for stage in STAGES:
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--stage",
                stage,
                "--data-dir",
                str(data_dir),
                "--output-dir",
                str(staging_dir),
            ]
            started = time.monotonic()
            logger.info("stage=%s status=started", stage)
            try:
                completed = subprocess.run(
                    command,
                    cwd=PROJECT_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                elapsed = time.monotonic() - started
                logger.error("stage=%s status=timeout elapsed_seconds=%.3f", stage, elapsed)
                if exc.stderr:
                    logger.error("stage=%s stderr=%s", stage, exc.stderr)
                return 1
            elapsed = time.monotonic() - started
            if completed.stdout.strip():
                logger.info("stage=%s output=%s", stage, completed.stdout.strip())
            if completed.returncode:
                logger.error(
                    "stage=%s status=failed exit_code=%d elapsed_seconds=%.3f stderr=%s",
                    stage,
                    completed.returncode,
                    elapsed,
                    completed.stderr.strip(),
                )
                return completed.returncode or 1
            logger.info("stage=%s status=complete elapsed_seconds=%.3f", stage, elapsed)
        try:
            _publish_outputs(staging_dir, output_dir)
        except Exception:
            logger.exception("pipeline status=publish_failed")
            return 1
    logger.info("pipeline status=complete")
    return 0


def _publish_outputs(staging_dir: Path, output_dir: Path) -> None:
    """Publish the batch only after the linker has completed successfully."""
    artifacts = (
        Path("processed/wallet_features.parquet"),
        Path("exports/flagged_wallets.csv"),
        Path("exports/flagged_wallets.parquet"),
        Path("exports/crosschain_matches.csv"),
        Path("exports/crosschain_matches.parquet"),
        Path("exports/cross_chain_clusters.json"),
    )
    missing = [relative for relative in artifacts if not (staging_dir / relative).is_file()]
    if missing:
        raise FileNotFoundError(f"pipeline outputs missing after successful stages: {missing}")
    for relative in artifacts:
        source = staging_dir / relative
        target = output_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)


def _run_signals(data_dir: Path, output_dir: Path) -> dict[str, int]:
    from src.model.apply import load_transactions
    from src.signals.features import build_features

    transactions = load_transactions(data_dir / "raw")
    known_bad = pd.read_csv(data_dir / "known_bad" / "known_bad.csv")
    features = build_features(transactions, known_bad)
    target = output_dir / "processed" / "wallet_features.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(target)
    return {"transactions": len(transactions), "wallet_chain_rows": len(features)}


def _run_model(data_dir: Path, output_dir: Path) -> dict[str, int]:
    import numpy as np
    import torch

    from src.export.reasons import format_reason
    from src.model.apply import SEED, _load_checkpoint, _role_map, load_transactions, score_wallets

    torch.manual_seed(SEED)
    np.random.seed(SEED)
    torch.use_deterministic_algorithms(True, warn_only=True)
    transactions = load_transactions(data_dir / "raw")
    known_bad = pd.read_csv(data_dir / "known_bad" / "known_bad.csv")
    roles = _role_map(data_dir / "processed" / "kaggle-etherscan-types" / "etherscan_account_types.csv")
    checkpoint = _load_checkpoint(
        data_dir / "processed" / "xblock-rgcn-final" / "xblock_phishing_results" / "xblock_rgcn_checkpoint.pt"
    )
    scores = score_wallets(transactions, known_bad, roles, checkpoint)
    eth_cutoff = float(checkpoint["threshold"]) * 100.0
    tron_cutoff = 75.0
    flagged = scores.loc[
        ((scores.chain == "ethereum") & (scores.risk_score >= eth_cutoff))
        | ((scores.chain == "tron") & (scores.risk_score >= tron_cutoff))
    ].copy()
    flagged["reason"] = [format_reason(chain, reason) for chain, reason in zip(flagged.chain, flagged.reason)]
    flagged.loc[:, "risk_score"] = flagged.risk_score.round(8)
    export_dir = output_dir / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    flagged[FLAGGED_COLUMNS].to_csv(export_dir / "flagged_wallets.csv", index=False)
    flagged[FLAGGED_COLUMNS].to_parquet(export_dir / "flagged_wallets.parquet", index=False)
    return {"scored_wallets": len(scores), "flagged_wallets": len(flagged)}


def _run_linker(data_dir: Path, output_dir: Path) -> dict[str, int]:
    from scripts.run_crosschain import export_crosschain_matches, generate_crosschain_matches
    from src.model.apply import load_transactions

    export_dir = output_dir / "exports"
    known_bad_dir = data_dir / "known_bad"
    flagged = pd.read_csv(export_dir / "flagged_wallets.csv", usecols=["wallet", "chain"], dtype="string")
    bridge_links = pd.read_csv(known_bad_dir / "bridge_links.csv", dtype="string")
    protocols = json.loads((known_bad_dir / "protocols.json").read_text(encoding="utf-8"))
    scoped_path = known_bad_dir / "scoped_funding_links.csv"
    scoped_links = pd.read_csv(scoped_path, dtype="string") if scoped_path.exists() else None
    transactions = load_transactions(data_dir / "raw")
    matches, metrics = generate_crosschain_matches(
        transactions, flagged, bridge_links, protocols, scoped_links
    )
    export_crosschain_matches(matches, export_dir)
    return metrics


def _execute_stage(stage: str, data_dir: Path, output_dir: Path) -> int:
    functions = {"signals": _run_signals, "model": _run_model, "linker": _run_linker}
    if stage not in functions:
        raise ValueError(f"unknown pipeline stage: {stage}")
    result = functions[stage](data_dir, output_dir)
    print(json.dumps(result, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="cached Team A data root")
    parser.add_argument("--output-dir", type=Path, default=DATA_DIR, help="pipeline artifact root")
    parser.add_argument("--timeout-seconds", type=float, default=900.0)
    parser.add_argument("--stage", choices=STAGES, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be greater than zero")
    if args.stage:
        try:
            return _execute_stage(args.stage, args.data_dir, args.output_dir)
        except Exception:
            logging.exception("stage=%s failed", args.stage)
            raise
    return _run_stages(args.data_dir, args.output_dir, args.timeout_seconds)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Pipeline stage failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
