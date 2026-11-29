import json
from pathlib import Path

import pytest

from scripts.handoff_team_b import handoff


def test_copy_is_exact_and_idempotent_without_extra_team_b_writes(tmp_path: Path) -> None:
    source = tmp_path / "source.json"
    team_b_data = tmp_path / "team_b" / "data"
    team_b_data.mkdir(parents=True)
    destination = team_b_data / "cross_chain_clusters.json"
    backup = tmp_path / "backup"
    source.write_bytes(b'[{"cluster_id":"c1"}]\n')

    assert handoff(source, destination, backup) is True
    assert destination.read_bytes() == source.read_bytes()
    files_after_copy = {path.relative_to(team_b_data) for path in team_b_data.rglob("*") if path.is_file()}
    assert files_after_copy == {Path("cross_chain_clusters.json")}

    assert handoff(source, destination, backup) is False
    assert list(backup.glob("*")) == []
    assert {path.relative_to(team_b_data) for path in team_b_data.rglob("*") if path.is_file()} == files_after_copy


def test_existing_destination_is_backed_up_before_replacement(tmp_path: Path) -> None:
    source = tmp_path / "source.json"
    destination = tmp_path / "team_b" / "data" / "cross_chain_clusters.json"
    destination.parent.mkdir(parents=True)
    backup = tmp_path / "backup"
    source.write_bytes(b"[]")
    destination.write_bytes(b"[{}]")

    handoff(source, destination, backup)

    backups = list(backup.glob("cross_chain_clusters_*.json"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"[{}]"
    assert destination.read_bytes() == b"[]"
    assert {path.name for path in destination.parent.iterdir()} == {"cross_chain_clusters.json"}


def test_empty_list_is_reported_and_copied(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "source.json"
    destination = tmp_path / "team_b" / "data" / "cross_chain_clusters.json"
    destination.parent.mkdir(parents=True)
    source.write_text(json.dumps([]), encoding="utf-8")

    assert handoff(source, destination, tmp_path / "backup") is True
    assert "EMPTY FEED (0 clusters)" in capsys.readouterr().out
    assert destination.read_text(encoding="utf-8") == "[]"


def test_missing_source_aborts_without_writing(tmp_path: Path) -> None:
    destination_dir = tmp_path / "team_b" / "data"
    destination_dir.mkdir(parents=True)
    destination = destination_dir / "cross_chain_clusters.json"

    with pytest.raises(FileNotFoundError):
        handoff(tmp_path / "missing.json", destination, tmp_path / "backup")

    assert list(destination_dir.iterdir()) == []
