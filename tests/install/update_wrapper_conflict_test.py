"""
The updater must not report success over a conflicted worktree.

`git stash pop` runs after a successful `git pull`. When the server holds a
local edit to a tracked file, the pop conflicts and leaves `<<<<<<<` markers
in the worktree. PHP then dies with ``Parse error: unexpected token <<`` and
the dashboard is cut mid-``<body>`` — black screen with the dark theme. The
wrapper used to swallow that whole class of failure: pop's stderr went to
``/dev/null`` and the exit code it reported was the pull's, so the update
modal announced success over a broken tree.

These tests drive the real ``git-pull`` verb in a scratch repository where
the pop genuinely conflicts.

Run with: python -m pytest tests/install/update_wrapper_conflict_test.py -v
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WRAPPER = (ROOT / "bin" / "chilemon-rpt").read_text(encoding="utf-8")


def _posix(path: Path) -> str:
    value = path.as_posix()
    if re.match(r"^[A-Za-z]:/", value):
        return "/mnt/" + value[0].lower() + value[2:]
    return value


def _pull_body() -> str:
    """Return the statements of the git-pull case, without label or ``;;``."""
    start = WRAPPER.index("    git-pull)")
    match = re.search(r"^    [a-z][a-z-]+\)$", WRAPPER[start + 1 :], re.MULTILINE)
    end = start + 1 + match.start() if match else len(WRAPPER)
    body = WRAPPER[start:end]
    return body[body.index(")") + 1 :].rsplit(";;", 1)[0]


def _harness(tmp_path: Path, *, local_edit: bool) -> Path:
    """Write a script that stages the conflict scenario then runs the verb."""
    home = tmp_path / "home"
    remote = tmp_path / "remote"
    work = tmp_path / "work"
    home.mkdir(parents=True, exist_ok=True)

    # The verb is written for /opt/chilemon; point it at the scratch clone.
    body = _pull_body().replace("cd /opt/chilemon", 'cd "$WORK"')
    assert 'cd "$WORK"' in body, "wrapper git-pull no longer cds into the repo"

    setup = f"""
set -u
export HOME="{_posix(home)}"
git config --global user.email "test@example.com"
git config --global user.name "ChileMon Test"
git config --global --add safe.directory "*"

REMOTE="{_posix(remote)}"
WORK="{_posix(work)}"

git init -q -b main "$REMOTE"
echo base > "$REMOTE/f.txt"
git -C "$REMOTE" add f.txt
git -C "$REMOTE" commit -qm "A"

git init -q -b main "$WORK"
git -C "$WORK" remote add origin "$REMOTE"
git -C "$WORK" pull -q origin main

"""
    if local_edit:
        # The incident: a tracked file edited directly on the server.
        setup += 'echo local > "$WORK/f.txt"\n'

    setup += """
# origin/main moves on while the local edit exists.
echo remote > "$REMOTE/f.txt"
git -C "$REMOTE" add f.txt
git -C "$REMOTE" commit -qm "B"

ensure_safe_directory() { :; }
"""
    script = tmp_path / "run.sh"
    script.write_text(setup + body + "\n", encoding="utf-8", newline="\n")
    return script


def _run(script: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", _posix(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_conflicted_stash_pop_fails_the_update(tmp_path: Path) -> None:
    """A pop that leaves conflict markers must fail loudly, not report success."""
    result = _run(_harness(tmp_path, local_edit=True))

    assert result.returncode != 0, result.stdout + result.stderr
    output = result.stdout + result.stderr
    assert "CONFLICT" in output, output
    assert "f.txt" in output, output


def test_clean_update_still_reports_the_pull_exit_code(tmp_path: Path) -> None:
    """The happy path keeps its contract: exit 0 and STASHED:0.

    It must also stay byte-identical to the pre-fix output: observing the pop
    is not a licence to leak its chatter into every successful update.
    """
    result = _run(_harness(tmp_path, local_edit=False))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "STASHED:0" in result.stdout, result.stdout
    assert "No stash entries found" not in result.stdout, result.stdout
    assert "Dropped refs/stash" not in result.stdout, result.stdout


def test_wrapper_observes_the_pop_result() -> None:
    """The pop must be captured, not discarded: silence is what hid the incident."""
    body = _pull_body()

    assert "git stash pop 2>/dev/null" not in body
    assert "POP_OUT=$(git stash pop 2>&1)" in body
    assert "POP_RC=$?" in body
