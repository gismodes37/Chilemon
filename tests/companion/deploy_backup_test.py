"""Unit tests for bin/deploy_companion.py.

Every test runs against temp directories and never touches the live
runtime under ~/.chilemon. Run with: python -m pytest tests/companion/deploy_backup_test.py -q
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "bin" / "deploy_companion.py"

_spec = importlib.util.spec_from_file_location("deploy_companion", SCRIPT)
assert _spec and _spec.loader
mod = importlib.util.module_from_spec(_spec)
sys.modules["deploy_companion"] = mod
_spec.loader.exec_module(mod)


def make_repo(root: Path) -> Path:
    """A minimal repo layout with packaged files plus junk that must not ship."""
    repo = root / "repo"
    (repo / "companion").mkdir(parents=True)
    (repo / "app" / "Services" / "WebRTCBridge").mkdir(parents=True)
    (repo / "companion" / "__pycache__").mkdir()

    (repo / "companion" / "audio.py").write_text("VALUE = 'audio'\n", encoding="utf-8")
    (repo / "companion" / "main.py").write_text("import audio\n", encoding="utf-8")
    (repo / "companion" / "config.toml").write_text("input_device = ''\n", encoding="utf-8")
    (repo / "companion" / "start-companion.bat").write_text("@echo off\n", encoding="utf-8")
    (repo / "companion" / "installer-template.bat.tpl").write_text("TPL\n", encoding="utf-8")
    (repo / "companion" / "__pycache__" / "audio.cpython-314.pyc").write_bytes(b"\x00")
    (repo / "companion" / "stdout.log").write_text("log noise\n", encoding="utf-8")

    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "Services" / "WebRTCBridge" / "iax2.py").write_text("IAX = 1\n", encoding="utf-8")
    (repo / "app" / "Services" / "Controller.php").write_text("<?php\n", encoding="utf-8")
    return repo


def make_runtime(root: Path) -> Path:
    """A minimal installed runtime with a stale file and a live log."""
    runtime = root / "src"
    (runtime / "companion").mkdir(parents=True)
    (runtime / "companion" / "audio.py").write_text("VALUE = 'stale'\n", encoding="utf-8")
    (runtime / "companion" / "removed_module.py").write_text("OLD = 1\n", encoding="utf-8")
    (runtime / "companion" / "stdout.log").write_text("running\n", encoding="utf-8")
    (runtime / "companion" / "__pycache__").mkdir()
    (runtime / "companion" / "__pycache__" / "audio.cpython-314.pyc").write_bytes(b"\x00")
    return runtime


# ------------------------------------------------------------- validate


def test_validate_sources_accepts_repo(tmp_path):
    repo = make_repo(tmp_path)
    assert mod.validate_sources(repo) == 4  # audio, main, __init__, iax2


def test_validate_sources_rejects_syntax_error(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "companion" / "broken.py").write_text("def oops(:\n", encoding="utf-8")
    with pytest.raises(mod.DeployError, match="validate: syntax error in companion/broken.py"):
        mod.validate_sources(repo)


def test_validate_sources_rejects_empty_repo(tmp_path):
    with pytest.raises(mod.DeployError, match="no Python sources"):
        mod.validate_sources(tmp_path / "missing")


# ----------------------------------------------------------- deploy+verify


def test_deploy_copies_packaged_files_only(tmp_path):
    repo = make_repo(tmp_path)
    runtime = make_runtime(tmp_path)

    count = mod.deploy_files(repo, runtime)

    # companion: audio.py main.py config.toml start-companion.bat
    #            installer-template.bat.tpl      = 5
    # app:       __init__.py iax2.py            = 2
    assert count == 7
    assert (runtime / "companion" / "audio.py").read_text(encoding="utf-8") == "VALUE = 'audio'\n"
    assert (runtime / "app" / "Services" / "WebRTCBridge" / "iax2.py").is_file()
    # Junk must never ship: PHP files and logs.
    assert not (runtime / "app" / "Services" / "Controller.php").exists()
    assert (runtime / "companion" / "stdout.log").read_text(encoding="utf-8") == "running\n"
    # Deploy does not delete runtime-only files (logs, removed modules).
    assert (runtime / "companion" / "removed_module.py").is_file()


def test_deploy_then_verify_is_clean(tmp_path):
    repo = make_repo(tmp_path)
    runtime = make_runtime(tmp_path)
    mod.deploy_files(repo, runtime)
    assert mod.verify_deploy(repo, runtime) == 7


def test_verify_deploy_detects_corruption(tmp_path):
    repo = make_repo(tmp_path)
    runtime = make_runtime(tmp_path)
    mod.deploy_files(repo, runtime)
    (runtime / "companion" / "audio.py").write_text("VALUE = 'tampered'\n", encoding="utf-8")
    with pytest.raises(mod.DeployError, match="verify: 0 missing, 1 differ"):
        mod.verify_deploy(repo, runtime)


def test_verify_deploy_detects_missing_file(tmp_path):
    repo = make_repo(tmp_path)
    runtime = make_runtime(tmp_path)
    mod.deploy_files(repo, runtime)
    (runtime / "companion" / "main.py").unlink()
    with pytest.raises(mod.DeployError, match="1 missing"):
        mod.verify_deploy(repo, runtime)


# --------------------------------------------------------------- snapshot


def test_snapshot_creates_timestamped_copy(tmp_path):
    runtime = make_runtime(tmp_path)
    backup = tmp_path / "backups"

    snap = mod.snapshot_runtime(runtime, backup)

    assert snap is not None and snap.parent == backup
    copied = snap / "companion" / "audio.py"
    assert copied.read_text(encoding="utf-8") == "VALUE = 'stale'\n"


def test_snapshot_skips_logs_and_pycache(tmp_path):
    runtime = make_runtime(tmp_path)
    snap = mod.snapshot_runtime(runtime, tmp_path / "backups")
    assert snap is not None
    names = {p.name for p in snap.rglob("*") if p.is_file()}
    assert "stdout.log" not in names
    assert not any("__pycache__" in p.parts for p in snap.rglob("*"))


def test_snapshot_returns_none_without_runtime(tmp_path):
    assert mod.snapshot_runtime(tmp_path / "absent", tmp_path / "backups") is None


def test_snapshot_and_restore_roundtrip(tmp_path):
    runtime = make_runtime(tmp_path)
    backup = tmp_path / "backups"
    snap = mod.snapshot_runtime(runtime, backup)
    assert snap is not None

    # Simulate a bad deploy: corrupt a snapshotted file and add a new one.
    (runtime / "companion" / "audio.py").write_text("BROKEN = True\n", encoding="utf-8")
    (runtime / "companion" / "main.py").write_text("BROKEN = True\n", encoding="utf-8")

    restored = mod.restore_snapshot(snap, runtime)

    assert restored == 2  # audio.py + removed_module.py (stdout.log excluded)
    # Snapshot files win...
    assert (runtime / "companion" / "audio.py").read_text(encoding="utf-8") == "VALUE = 'stale'\n"
    # ...and packaged files added after the snapshot are removed again.
    assert not (runtime / "companion" / "main.py").exists()
    # Runtime output is never touched by cleanup.
    assert (runtime / "companion" / "stdout.log").is_file()


def test_restore_rejects_missing_snapshot(tmp_path):
    with pytest.raises(mod.DeployError, match="snapshot not found"):
        mod.restore_snapshot(tmp_path / "nope", tmp_path / "src")


def test_restore_rejects_empty_snapshot(tmp_path):
    empty = tmp_path / "snap"
    empty.mkdir()
    with pytest.raises(mod.DeployError, match="snapshot is empty"):
        mod.restore_snapshot(empty, tmp_path / "src")


# ------------------------------------------------------------ list + prune


def _mk_snap(backup: Path, name: str, marker: str) -> Path:
    snap = backup / name
    snap.mkdir(parents=True)
    (snap / "companion").mkdir()
    (snap / "companion" / "audio.py").write_text(marker, encoding="utf-8")
    return snap


def test_list_snapshots_sorted_oldest_first(tmp_path):
    backup = tmp_path / "backups"
    _mk_snap(backup, "20261218-100000", "a")
    _mk_snap(backup, "20261218-090000", "b")
    _mk_snap(backup, "20261218-110000", "c")
    names = [p.name for p in mod.list_snapshots(backup)]
    assert names == ["20261218-090000", "20261218-100000", "20261218-110000"]


def test_list_snapshots_without_backup_dir(tmp_path):
    assert mod.list_snapshots(tmp_path / "absent") == []


def test_prune_keeps_newest(tmp_path):
    backup = tmp_path / "backups"
    for i in range(1, 5):
        _mk_snap(backup, f"20261218-09000{i}", str(i))

    removed = mod.prune_snapshots(2, backup)

    assert [p.name for p in removed] == ["20261218-090001", "20261218-090002"]
    remaining = [p.name for p in mod.list_snapshots(backup)]
    assert remaining == ["20261218-090003", "20261218-090004"]


def test_prune_never_removes_everything(tmp_path):
    backup = tmp_path / "backups"
    _mk_snap(backup, "20261218-090001", "only")
    removed = mod.prune_snapshots(0, backup)
    assert removed == []
    assert len(mod.list_snapshots(backup)) == 1
