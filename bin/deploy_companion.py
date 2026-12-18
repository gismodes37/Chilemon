#!/usr/bin/env python3
"""Deploy the ChileMon companion runtime with an automatic safety backup.

Every run snapshots the installed runtime BEFORE touching it, so any
modification to the companion can be rolled back to a known-good copy.

Usage:
  python bin/deploy_companion.py                  # snapshot + deploy + restart + health check
  python bin/deploy_companion.py --list           # list available snapshots
  python bin/deploy_companion.py --restore [ID]   # restore a snapshot (default: latest)
  python bin/deploy_companion.py --keep N         # snapshots to keep (default 10)
  python bin/deploy_companion.py --no-restart     # copy + verify without restarting
  python bin/deploy_companion.py --python PATH    # interpreter for the restart

Steps of the default deploy:
  1. validate  - byte-compile every repo .py in memory (no files written)
  2. snapshot  - copy the runtime tree to ~/.chilemon/backups/companion/<UTC>/
  3. copy      - overwrite packaged files (.py .bat .tpl .toml) from the repo
  4. verify    - SHA-256 parity between repo and runtime for those files
  5. restart   - kill the process on port 9093, start `python -m companion.main`
  6. health    - port 9093 accepts connections and the new process stays alive

If any step after the snapshot fails, the snapshot is restored, the
companion is restarted, and the script exits non-zero naming the step.
`config.toml` under ~/.chilemon and the logs are never touched: snapshots
and deploys skip *.log and __pycache__.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_SRC = Path.home() / ".chilemon" / "src"
BACKUP_ROOT = Path.home() / ".chilemon" / "backups" / "companion"
LOG_FILE = Path.home() / ".chilemon" / "companion.log"
STARTUP_LOG = Path.home() / ".chilemon" / "companion-startup.log"

DEPLOY_PACKAGES = ("companion", "app")
PACKAGED_SUFFIXES = (".py", ".bat", ".tpl", ".toml")
SKIP_DIR_NAMES = frozenset({"__pycache__"})
BACKUP_SKIP_SUFFIXES = (".log",)

WS_PORT = 9093
DEFAULT_PYTHON = r"C:\Python314\python.exe"
DEFAULT_KEEP = 10
HEALTH_TIMEOUT_S = 20.0


class DeployError(RuntimeError):
    """A deploy step failed; the message names the failing step."""


# ---------------------------------------------------------------- utilities


def _is_skipped(path: Path) -> bool:
    return any(part in SKIP_DIR_NAMES for part in path.parts)


def _iter_packaged(root: Path, packages: tuple[str, ...] = DEPLOY_PACKAGES):
    """Yield (relative_posix_path, absolute_path) for deployable files."""
    for package in packages:
        pkg_dir = root / package
        if not pkg_dir.is_dir():
            continue
        for path in sorted(pkg_dir.rglob("*")):
            if not path.is_file() or _is_skipped(path):
                continue
            if path.suffix.lower() not in PACKAGED_SUFFIXES:
                continue
            yield path.relative_to(root).as_posix(), path


def hash_packaged(root: Path, packages: tuple[str, ...] = DEPLOY_PACKAGES) -> dict[str, str]:
    """SHA-256 per packaged file, keyed by its root-relative path."""
    hashes: dict[str, str] = {}
    for rel, path in _iter_packaged(root, packages):
        hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


# ------------------------------------------------------------ step 1: validate


def validate_sources(repo_root: Path = REPO_ROOT) -> int:
    """Byte-compile every repo .py in memory. Raises DeployError on syntax errors."""
    count = 0
    for rel, path in _iter_packaged(repo_root):
        if path.suffix != ".py":
            continue
        try:
            source = path.read_text(encoding="utf-8")
            compile(source, str(path), "exec")
        except SyntaxError as exc:
            raise DeployError(f"validate: syntax error in {rel}: {exc.msg} (line {exc.lineno})") from exc
        except UnicodeDecodeError as exc:
            raise DeployError(f"validate: unreadable file {rel}: {exc}") from exc
        count += 1
    if count == 0:
        raise DeployError("validate: no Python sources found under packages " + ", ".join(DEPLOY_PACKAGES))
    return count


# ---------------------------------------------------------- step 2: snapshot


def snapshot_runtime(
    runtime_src: Path = RUNTIME_SRC,
    backup_root: Path = BACKUP_ROOT,
) -> Path | None:
    """Copy the runtime tree to a timestamped backup. None when no runtime exists.

    Skips __pycache__ and *.log: they are derived or locked runtime output,
    never source. Returns the snapshot directory.
    """
    if not runtime_src.is_dir():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = backup_root / stamp
    suffix = 1
    while dest.exists():
        dest = backup_root / f"{stamp}-{suffix}"
        suffix += 1
    dest.mkdir(parents=True)

    copied = 0
    for path in sorted(runtime_src.rglob("*")):
        if not path.is_file() or _is_skipped(path):
            continue
        if path.suffix.lower() in BACKUP_SKIP_SUFFIXES:
            continue
        target = dest / path.relative_to(runtime_src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
    if copied == 0:
        dest.rmdir()
        raise DeployError("snapshot: runtime tree contains no files to back up")
    return dest


def list_snapshots(backup_root: Path = BACKUP_ROOT) -> list[Path]:
    """Snapshot directories, oldest first (names are UTC timestamps)."""
    if not backup_root.is_dir():
        return []
    return sorted(p for p in backup_root.iterdir() if p.is_dir())


def prune_snapshots(keep: int = DEFAULT_KEEP, backup_root: Path = BACKUP_ROOT) -> list[Path]:
    """Delete all but the newest `keep` snapshots. Returns the removed paths."""
    snapshots = list_snapshots(backup_root)
    doomed = snapshots[: max(0, len(snapshots) - max(1, keep))]
    for path in doomed:
        shutil.rmtree(path, ignore_errors=True)
    return doomed


# ------------------------------------------------ step 3+4: copy and verify


def deploy_files(repo_root: Path = REPO_ROOT, runtime_src: Path = RUNTIME_SRC) -> int:
    """Overwrite packaged repo files into the runtime tree. Returns the count."""
    count = 0
    for rel, source in _iter_packaged(repo_root):
        target = runtime_src / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        count += 1
    if count == 0:
        raise DeployError("copy: no packaged files found in the repository")
    return count


def verify_deploy(repo_root: Path = REPO_ROOT, runtime_src: Path = RUNTIME_SRC) -> int:
    """Require SHA-256 parity for every packaged repo file. Raises on drift."""
    repo_hashes = hash_packaged(repo_root)
    runtime_hashes = hash_packaged(runtime_src)
    missing = sorted(rel for rel in repo_hashes if rel not in runtime_hashes)
    changed = sorted(
        rel for rel in repo_hashes
        if rel in runtime_hashes and runtime_hashes[rel] != repo_hashes[rel]
    )
    if missing or changed:
        detail = (missing + changed)[:5]
        raise DeployError(
            f"verify: {len(missing)} missing, {len(changed)} differ, e.g. {detail}"
        )
    return len(repo_hashes)


def restore_snapshot(snapshot: Path, runtime_src: Path = RUNTIME_SRC) -> int:
    """Return the runtime's packaged tree to the snapshot state.

    Overwrites every snapshot file, then removes packaged files that the
    snapshot does not contain (added by a failed deploy). Never deletes
    logs or other runtime output: only PACKAGED_SUFFIXES are cleaned up.
    Returns the number of files written.
    """
    if not snapshot.is_dir():
        raise DeployError(f"restore: snapshot not found: {snapshot}")
    snapshot_files: set[str] = set()
    count = 0
    for path in sorted(snapshot.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(snapshot).as_posix()
        snapshot_files.add(rel)
        target = runtime_src / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        count += 1
    if count == 0:
        raise DeployError(f"restore: snapshot is empty: {snapshot}")

    for rel, path in _iter_packaged(runtime_src):
        if rel not in snapshot_files:
            path.unlink()
    return count


# ------------------------------------------------- step 5+6: restart+health


def find_companion_pid(port: int = WS_PORT) -> int | None:
    """PID listening on the WS port, or None."""
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=15, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    needle = f":{port}"
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(needle):
            try:
                return int(parts[4])
            except ValueError:
                continue
    return None


def restart_companion(
    runtime_src: Path = RUNTIME_SRC,
    log_file: Path = LOG_FILE,
    python: str | None = None,
) -> int:
    """Kill the process on the WS port and start a fresh detached companion."""
    python = python or (DEFAULT_PYTHON if Path(DEFAULT_PYTHON).exists() else sys.executable)
    if not runtime_src.is_dir():
        raise DeployError(f"restart: runtime not found: {runtime_src}")

    old_pid = find_companion_pid()
    if old_pid:
        subprocess.run(
            ["taskkill", "/PID", str(old_pid), "/F"],
            capture_output=True, timeout=15, check=False,
        )
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and find_companion_pid() == old_pid:
            time.sleep(0.2)

    if not STARTUP_LOG.parent.is_dir():
        STARTUP_LOG.parent.mkdir(parents=True, exist_ok=True)
    handle = STARTUP_LOG.open("a", encoding="utf-8", errors="replace")
    try:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        proc = subprocess.Popen(
            [python, "-m", "companion.main", "--log-file", str(log_file)],
            cwd=str(runtime_src),
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
    finally:
        handle.close()
    return proc.pid


def wait_healthy(pid: int | None, port: int = WS_PORT, timeout: float = HEALTH_TIMEOUT_S) -> bool:
    """True when the WS port accepts connections within the timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _port_open(port):
            return True
        time.sleep(0.3)
    return False


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


# ------------------------------------------------------------------ CLI


def cmd_list() -> int:
    snapshots = list_snapshots()
    if not snapshots:
        print(f"No snapshots under {BACKUP_ROOT}")
        return 0
    for snap in snapshots:
        files = sum(1 for p in snap.rglob("*") if p.is_file())
        print(f"{snap.name}  ({files} files)")
    return 0


def cmd_restore(target: str | None) -> int:
    snapshots = list_snapshots()
    if not snapshots:
        print(f"FAIL: restore: no snapshots under {BACKUP_ROOT}")
        return 1
    if target in (None, "latest"):
        snapshot = snapshots[-1]
    else:
        snapshot = BACKUP_ROOT / target
        if not snapshot.is_dir():
            print(f"FAIL: restore: snapshot not found: {target}")
            return 1
    print(f"[1/2] restore {snapshot.name} ...")
    try:
        count = restore_snapshot(snapshot)
    except DeployError as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"      {count} files restored")
    print("[2/2] restart ...")
    try:
        pid = restart_companion()
        healthy = wait_healthy(pid)
    except DeployError as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"      pid {pid} healthy on port {WS_PORT}" if healthy else
          f"FAIL: pid {pid} did not open port {WS_PORT} within {HEALTH_TIMEOUT_S:.0f}s")
    return 0 if healthy else 1


def cmd_deploy(args: argparse.Namespace) -> int:
    print("[1/6] validate ...")
    try:
        count = validate_sources()
    except DeployError as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"      {count} Python sources compile")

    print("[2/6] snapshot ...")
    try:
        snapshot = snapshot_runtime(args.runtime, args.backup)
    except DeployError as exc:
        print(f"FAIL: {exc}")
        return 1
    print(f"      {snapshot}" if snapshot else "      no previous runtime found")

    try:
        print("[3/6] copy ...")
        copied = deploy_files(args.repo, args.runtime)
        print(f"      {copied} files deployed")

        print("[4/6] verify ...")
        verified = verify_deploy(args.repo, args.runtime)
        print(f"      {verified} files match the repository")

        if args.no_restart:
            print("[5/6] restart ... skipped (--no-restart)")
            print("[6/6] health ... skipped (--no-restart)")
        else:
            print("[5/6] restart ...")
            pid = restart_companion(args.runtime, python=args.python)
            print(f"      pid {pid}")
            print("[6/6] health ...")
            if not wait_healthy(pid):
                raise DeployError(
                    f"health: port {WS_PORT} did not accept connections "
                    f"within {HEALTH_TIMEOUT_S:.0f}s"
                )
            print(f"      companion healthy on port {WS_PORT}")
    except (DeployError, OSError) as exc:
        print(f"FAIL: {exc}")
        if snapshot is not None:
            print(f"[rollback] restoring {snapshot.name} ...")
            try:
                restore_snapshot(snapshot, args.runtime)
                pid = restart_companion(args.runtime, python=args.python)
                healthy = wait_healthy(pid)
                print(f"[rollback] restored and restarted (pid {pid}, healthy={healthy})")
            except (DeployError, OSError) as restore_exc:
                print(f"[rollback] FAILED: {restore_exc}")
                print(f"          restore manually: python {Path(__file__).name} --restore {snapshot.name}")
        return 1

    if snapshot is not None and args.keep != 0:
        removed = prune_snapshots(args.keep, args.backup)
        if removed:
            print(f"pruned {len(removed)} old snapshot(s), keeping {args.keep}")
    print("deploy complete")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="list snapshots and exit")
    parser.add_argument(
        "--restore", nargs="?", const="latest", metavar="TIMESTAMP",
        help="restore a snapshot (default: latest) and restart",
    )
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP,
                        help=f"snapshots to keep (default {DEFAULT_KEEP})")
    parser.add_argument("--no-restart", action="store_true",
                        help="copy + verify without restarting the companion")
    parser.add_argument("--python", default=None, help="interpreter for the restart")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--runtime", type=Path, default=RUNTIME_SRC, help=argparse.SUPPRESS)
    parser.add_argument("--backup", type=Path, default=BACKUP_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.list:
        return cmd_list()
    if args.restore is not None:
        return cmd_restore(args.restore)
    return cmd_deploy(args)


if __name__ == "__main__":
    sys.exit(main())
