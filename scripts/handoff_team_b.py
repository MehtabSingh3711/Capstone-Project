"""Copy Team A's cross-chain cluster feed to Team B."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def handoff(source: Path, destination: Path, backup_dir: Path) -> bool:
    """Copy source bytes to destination; return whether destination changed."""
    source_bytes = source.read_bytes()
    payload = json.loads(source_bytes)
    if payload == []:
        print("EMPTY FEED (0 clusters)")

    if destination.exists() and destination.read_bytes() == source_bytes:
        print("Feed already current; no copy needed.")
        return False
    if not destination.parent.is_dir():
        raise FileNotFoundError(f"Destination directory does not exist: {destination.parent}")

    if destination.exists():
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup = backup_dir / f"cross_chain_clusters_{timestamp}.json"
        backup.write_bytes(destination.read_bytes())

    destination.write_bytes(source_bytes)
    print(f"Copied feed to {destination}.")
    return True


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path,
        default=repo_root / "data/exports/cross_chain_clusters.json",
    )
    parser.add_argument(
        "--destination", type=Path,
        default=repo_root / "Capstone_Project_Hardik_Part/data/cross_chain_clusters.json",
    )
    parser.add_argument(
        "--backup-dir", type=Path,
        default=repo_root / "data/processed/teamb_backup",
    )
    args = parser.parse_args()
    handoff(args.source, args.destination, args.backup_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
