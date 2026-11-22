from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

def _resolve(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _add_source_args(parser: argparse.ArgumentParser) -> None:
    for source in ("xblock", "poison-hunter", "heldout-xblock", "heldout-poison-hunter"):
        key = source.replace("-", "_")
        parser.add_argument(f"--{source}-edges", dest=f"{key}_edges")
        parser.add_argument(f"--{source}-labels", dest=f"{key}_labels")


def validate_eth_source_disjoint(sources) -> None:
    """Reject repeated supervised wallet labels while allowing shared context nodes."""
    seen = {}
    for source, chain, _, labels in sources:
        if chain != "ethereum" or labels.empty:
            continue
        for wallet in labels.loc[labels["label"] >= 0, "wallet"]:
            if wallet in seen:
                raise ValueError(f"supervised Ethereum wallet overlap across sources {seen[wallet]} and {source}")
            seen[wallet] = source


def prepare_features(args: argparse.Namespace) -> dict:
    import torch
    from src.model.data import iter_snapshots, load_common_csv, load_elliptic

    output_dir = _resolve(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    sources = [("elliptic", "bitcoin", *load_elliptic(_resolve(args.data_dir), args.max_edges, args.max_pairs_per_tx))]
    for source in ("xblock", "poison-hunter", "heldout-xblock", "heldout-poison-hunter"):
        key = source.replace("-", "_")
        edge_path, label_path = getattr(args, f"{key}_edges"), getattr(args, f"{key}_labels")
        if bool(edge_path) != bool(label_path):
            raise ValueError(f"--{source}-edges and --{source}-labels must be supplied together")
        if edge_path:
            edges, labels = load_common_csv(_resolve(edge_path), _resolve(label_path), args.max_edges)
            sources.append((source, "ethereum", edges, labels))

    validate_eth_source_disjoint(sources)

    manifest = {"snapshots": []}
    for source, chain, edges, labels in sources:
        for snapshot in iter_snapshots(edges, labels, source, chain):
            relative = Path(source) / f"step-{snapshot['time_step']:012d}.pt"
            target = output_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            torch.save(snapshot, target)
            manifest["snapshots"].append(relative.as_posix())
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"manifest": manifest_path, "snapshot_count": len(manifest["snapshots"])}


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare bounded, time-causal wallet graph snapshots.")
    parser.add_argument("--data-dir", default="data/raw/elliptic", help="Directory containing the five Elliptic++ CSV files")
    parser.add_argument("--output-dir", default="data/processed/features", help="Output directory for .pt snapshots and manifest.json")
    parser.add_argument("--max-edges", type=int, default=4_000_000, help="Hard cap on loaded rows and expanded wallet edges; overflow fails")
    parser.add_argument("--max-pairs-per-tx", type=int, default=25_000, help="Hard cap on one Bitcoin transaction's input/output expansion")
    _add_source_args(parser)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    result = prepare_features(parse_args(argv))
    print(f"Saved {result['snapshot_count']} snapshots; manifest: {result['manifest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
