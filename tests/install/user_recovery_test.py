"""The installer's final screen must tell a locked-out user how to get back in.

A fresh install ends with print_final_banner(). If that screen only shows the
URL and credentials, someone who later forgets or loses the admin password has
no recovery path printed anywhere on the box.
"""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "install" / "install_chilemon.sh"
RESET_PASSWORD = ROOT / "bin" / "reset-password.php"


def _posix(path: Path) -> str:
    value = path.as_posix()
    if re.match(r"^[A-Za-z]:/", value):
        return "/mnt/" + value[0].lower() + value[2:]
    return value


def _run_banner(tmp_path: Path) -> subprocess.CompletedProcess[str]:
    lines = INSTALLER.read_text(encoding="utf-8", errors="replace").splitlines()
    if lines and lines[-1].strip() == 'main "$@"':
        lines = lines[:-1]

    sourced = tmp_path / "installer_sourced.sh"
    sourced.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    script = tmp_path / "harness.sh"
    script.write_text(
        "\n".join(
            [
                "set -Eeuo pipefail",
                f'source "{_posix(sourced)}"',
                "set +e",
                "ok() { :; }",
                "warn() { :; }",
                "info() { :; }",
                "step() { :; }",
                "git() { echo abc1234; }",
                'print_final_banner "494780" "192.168.0.109" "admin" "admin" "http" "S3cret-Pass-123"',
            ]
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return subprocess.run(
        ["bash", _posix(script)],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_final_banner_prints_user_recovery_commands(tmp_path: Path) -> None:
    """A locked-out user must find the recovery commands on the final screen."""
    result = _run_banner(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    out = result.stdout
    assert "¿Olvidó su usuario o quiere cambiarlo?" in out
    assert "bin/create-user.php" in out
    assert "bin/reset-password.php" in out
    assert "bin/set-admin.php" in out
    # Must be runnable as www-data, the owner of data/chilemon.sqlite.
    assert "sudo -u www-data php" in out


def test_final_banner_prints_data_and_log_locations(tmp_path: Path) -> None:
    """Where the DB and logs live is the first thing support asks for."""
    result = _run_banner(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "chilemon.sqlite" in result.stdout
    assert "logs" in result.stdout


def test_final_banner_still_shows_welcome_and_url(tmp_path: Path) -> None:
    """The earlier regression: welcome + paste-ready URL must not disappear."""
    result = _run_banner(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "¡Bienvenido a ChileMon!" in result.stdout
    assert "http://192.168.0.109/chilemon" in result.stdout.splitlines()


def test_reset_password_writes_the_real_schema_column() -> None:
    """bin/reset-password.php must target password_hash, not a phantom column.

    The users table (install/sql/schema.sql) defines password_hash. Writing to
    `password` raises "no such column" and the recovery command fails silently
    for the very user who needs it.
    """
    source = RESET_PASSWORD.read_text(encoding="utf-8", errors="replace")

    assert "UPDATE users SET password_hash = ?" in source
    assert not re.search(r"UPDATE\s+users\s+SET\s+password\s*=", source, re.I)
    # Column name comes from the schema, which is the single source of truth.
    schema = (ROOT / "install" / "sql" / "schema.sql").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "password_hash TEXT NOT NULL" in schema


def test_reset_password_never_touches_the_phantom_column() -> None:
    """No leftover write to a column the schema does not define."""
    source = RESET_PASSWORD.read_text(encoding="utf-8", errors="replace")
    writes = re.findall(r"UPDATE\s+users\s+SET\s+(\w+)", source, re.I)
    assert writes, "expected an UPDATE against users"
    for column in writes:
        assert column == "password_hash", f"unexpected column {column!r}"


def test_official_install_docs_do_not_pin_a_dead_tag() -> None:
    """Pinning a tag that predates the welcome banner reproduces the bug.

    Every doc that publishes an install command must clone the installable
    branch, matching README.md, so a fresh install gets the full final screen.
    """
    docs = [
        ROOT / "AGENTS.md",
        ROOT / "README.md",
        ROOT / "README_ES.md",
        ROOT / "docs" / "GUIA_RAPIDA_INSTALACION_CHILEMON.md",
        ROOT / "docs" / "INSTALACION_TECNICA_CHILEMON.md",
    ]
    for doc in docs:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert "git clone -b" not in text, f"{doc.name} pins a branch/tag"
        if "github.com/gismodes37/Chilemon.git /opt/chilemon" in text:
            assert "sudo git clone https://github.com/gismodes37/Chilemon.git" in text, doc
