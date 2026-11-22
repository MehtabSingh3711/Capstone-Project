"""Train GraphSAGE from a prepared snapshot manifest (CPU or torchrun DDP)."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.model.train import train_from_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="JSON containing relative snapshot paths")
    parser.add_argument("--output-dir", default="docs/metrics")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--hidden-channels", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--train-sources", default="elliptic",
        help="comma-separated subset of elliptic,xblock,poison-hunter",
    )
    parser.add_argument("--smoke-assert-ddp", action="store_true",
                        help="assert both torchrun ranks performed optimization")
    args = parser.parse_args()
    result = train_from_manifest(
        Path(args.manifest), Path(args.output_dir), epochs=args.epochs,
        batch_size=args.batch_size, hidden_channels=args.hidden_channels,
        learning_rate=args.learning_rate, seed=args.seed,
        train_sources={source.strip().lower() for source in args.train_sources.split(",") if source.strip()},
        smoke_assert_ddp=args.smoke_assert_ddp,
    )
    if result is not None:
        print(f"Saved GraphSAGE checkpoint and metrics to {Path(args.output_dir).resolve()}")


if __name__ == "__main__":
    main()
