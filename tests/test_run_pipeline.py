from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

from scripts import run_pipeline


def test_stages_run_in_order_and_publish_only_after_success(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        stage = command[command.index("--stage") + 1]
        calls.append((stage, Path(command[command.index("--output-dir") + 1])))
        return SimpleNamespace(returncode=0, stdout='{"ok": true}', stderr="")

    def fake_publish(staging, output):
        calls.append(("publish", staging))

    monkeypatch.setattr(run_pipeline.subprocess, "run", fake_run)
    monkeypatch.setattr(run_pipeline, "_publish_outputs", fake_publish)

    assert run_pipeline._run_stages(tmp_path / "data", tmp_path / "output", 5) == 0
    assert [call[0] for call in calls] == ["signals", "model", "linker", "publish"]
    assert len({call[1] for call in calls[:3]}) == 1


def test_stage_failure_is_fail_fast_and_preserves_existing_exports(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    exports = output_dir / "exports"
    exports.mkdir(parents=True)
    old_flagged = exports / "flagged_wallets.csv"
    old_flagged.write_text("previous\n", encoding="utf-8")
    calls = []

    def fake_run(command, **kwargs):
        stage = command[command.index("--stage") + 1]
        calls.append(stage)
        if stage == "model":
            return SimpleNamespace(returncode=9, stdout="", stderr="missing checkpoint")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def forbidden_publish(*_args):
        raise AssertionError("failed stage must not publish")

    monkeypatch.setattr(run_pipeline.subprocess, "run", fake_run)
    monkeypatch.setattr(run_pipeline, "_publish_outputs", forbidden_publish)

    assert run_pipeline._run_stages(tmp_path / "data", output_dir, 5) == 9
    assert calls == ["signals", "model"]
    assert old_flagged.read_text(encoding="utf-8") == "previous\n"
    assert "status=failed" in (output_dir / "logs" / "pipeline.log").read_text(encoding="utf-8")


def test_timeout_returns_nonzero_and_logs_stage(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"

    def fake_run(_command, **_kwargs):
        raise subprocess.TimeoutExpired("signals", timeout=1, stderr="stage hung")

    monkeypatch.setattr(run_pipeline.subprocess, "run", fake_run)

    assert run_pipeline._run_stages(tmp_path / "data", output_dir, 1) == 1
    log = (output_dir / "logs" / "pipeline.log").read_text(encoding="utf-8")
    assert "stage=signals status=timeout" in log
    assert "stage hung" in log


def test_publish_requires_all_contract_artifacts(tmp_path):
    staging = tmp_path / "staging"
    output = tmp_path / "output"
    (staging / "exports").mkdir(parents=True)
    (staging / "exports" / "flagged_wallets.csv").write_text("new\n", encoding="utf-8")
    published = output / "exports" / "flagged_wallets.csv"
    published.parent.mkdir(parents=True)
    published.write_text("old\n", encoding="utf-8")

    try:
        run_pipeline._publish_outputs(staging, output)
    except FileNotFoundError as exc:
        assert "wallet_features.parquet" in str(exc)
    else:
        raise AssertionError("incomplete stage outputs must fail publication")
    assert published.read_text(encoding="utf-8") == "old\n"


def test_unknown_internal_stage_is_rejected(tmp_path):
    try:
        run_pipeline._execute_stage("training", tmp_path, tmp_path)
    except ValueError as exc:
        assert "unknown pipeline stage" in str(exc)
    else:
        raise AssertionError("unknown stage should fail")
