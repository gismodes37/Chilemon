"""Contract tests for the official one-line install command published in the repo.

The published command is plain and copy-pasteable: it downloads bootstrap.sh and
runs it. No tmux, no alternate screen, no "Press Enter to close this panel".
The installer asks for the values the operator may want to customize, each one
pre-filled with an auto-detected default (Enter accepts it).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    ROOT / "README.md",
    ROOT / "README_ES.md",
    ROOT / "docs" / "index.html",
    ROOT / "docs" / "index_en.html",
)

BOOTSTRAP_URL = "https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh"
PLAIN_COMMAND = f"curl -fsSL {BOOTSTRAP_URL} -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh"
SUMMARY_PATH = "/opt/chilemon/logs/install-summary.txt"
SUMMARY_DOCS = (
    ROOT / "README.md",
    ROOT / "README_ES.md",
    ROOT / "docs" / "PROTOCOLO_PRUEBAS_CHILEMON.md",
)
INSTALLER = ROOT / "install" / "install_chilemon.sh"


def test_all_official_docs_publish_the_plain_install_command():
    # The command must be runnable as-is on a fresh node: download + run.
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert PLAIN_COMMAND in text, doc


def test_no_official_doc_mentions_tmux():
    # tmux was the source of the frozen-panel problem. No official doc may keep
    # a tmux install line, a reattach hint, or a copy-mode scroll hint.
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace").lower()
        assert "tmux" not in text, doc


def test_no_official_doc_tells_the_operator_to_press_enter_to_close():
    # The old command held the panel open with `read _`; the banner is now
    # recoverable from disk, so nothing has to be held on screen.
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert "Press Enter to close this panel" not in text, doc


def test_docs_explain_how_to_recover_after_an_ssh_drop():
    # Re-running the same command is safe: the installer is an idempotent step
    # sequence that auto-detects NEW vs UPDATE. The record of a finished run
    # always lives in the summary file.
    for doc in SUMMARY_DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert SUMMARY_PATH in text, doc


OVERRIDE_FLAGS = ("--node", "--host", "--tagline", "--hub-url")


def test_docs_publish_the_override_flags():
    # The flags are the documented way to run the installer without prompts
    # (or to override any detected default); every official doc that publishes
    # the command must also publish how to override its values.
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        for flag in OVERRIDE_FLAGS:
            assert flag in text, f"{doc}: missing {flag}"


def test_readmes_show_the_final_access_block():
    # The operator only sees the end of the output after an SSH drop, so the
    # READMEs must show the block the installer prints last, by its real name.
    for doc in (ROOT / "README.md", ROOT / "README_ES.md"):
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert "ACCESO A CHILEMON" in text, doc


def test_installer_persists_the_summary_outside_the_terminal():
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "install-summary.txt" in script, INSTALLER


def _read_lines():
    """Every `read ...` invocation in the installer (comments excluded)."""
    text = INSTALLER.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("read "):
            yield stripped


def test_installer_prompts_enable_readline_so_arrows_edit_the_text():
    # Without `-e`, bash reads in canonical mode: an arrow key is inserted as a
    # literal escape sequence (^[[D) instead of moving the cursor, so the
    # operator cannot go back and fix a typo in the descriptive text.
    prompts = [line for line in _read_lines() if "-p " in line]
    assert prompts, INSTALLER
    for line in prompts:
        assert "read -r -e -p" in line, line


def test_installer_has_no_silent_password_prompt():
    # The installer never asks for a secret on the keyboard: AMI credentials
    # come from /etc/asterisk/manager.conf via detect_ami_secret. No `-s`
    # prompt exists that could echo or silently swallow a typed secret.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    silent = [
        line.strip()
        for line in script.splitlines()
        if line.strip().startswith("read ") and re.search(r"(^|\s)-s(\s|$)", line)
    ]
    assert not silent, INSTALLER


def test_installer_detects_ami_credentials_instead_of_asking():
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "detect_ami_secret" in script, INSTALLER
    assert "detect_ami_user" in script, INSTALLER
    assert "detect_ami_host" in script, INSTALLER


def test_installer_asks_with_detected_defaults():
    # NEW mode must ask for the values the operator may want to customize, each
    # one pre-filled with an auto-detected default: Enter accepts, typing wins.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "read_with_default" in script, INSTALLER
    # The four NEW-mode prompts: node, server host, tagline, hub URL.
    for prompt in (
        "N° de nodo ASL",
        "Servidor (URL de acceso)",
        "Texto del encabezado",
        "URL del hub del mapa comunitario",
    ):
        assert f'"{prompt}: "' in script, prompt


def test_installer_prompts_fall_back_to_the_default_without_a_tty():
    # Unattended runs (no TTY) must not hang: the helper returns the default.
    body = "\n".join(_installer_function("read_with_default"))
    assert "[[ ! -t 0 ]]" in body, INSTALLER
    assert 'printf \'%s\' "$default"' in body, INSTALLER


def test_installer_has_no_tmux():
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "tmux" not in script.lower(), INSTALLER
    assert "${TMUX}" not in script, INSTALLER


def _installer_function(name):
    lines = INSTALLER.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{name}() {{"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
    return lines[start : end + 1]


def test_final_banner_ends_with_the_access_data():
    # After an SSH drop the only thing visible on reconnect is the end of the
    # output. The data the operator needs (address, web user, password) must be
    # the LAST thing printed, not the decorative header at the top.
    body = _installer_function("print_final_banner")
    joined = "\n".join(body)
    assert "ACCESO A CHILEMON" in joined, INSTALLER
    assert joined.index("Gracias por usar") < joined.index("ACCESO A CHILEMON"), INSTALLER
    tail = "\n".join(body[-25:])
    for needed in (
        "${web_proto}://${server_host}/chilemon",
        "Usuario web",
        "Contraseña web",
        "install-summary.txt",
    ):
        assert needed in tail, needed


def test_summary_is_written_readable_on_disk():
    # The summary file must be stored without terminal colors so `cat` shows
    # plain text, and it must be owned so the web user can read it.
    body = "\n".join(_installer_function("validate_installation"))
    assert "sed -E 's/\\x1B\\[[0-9;]*[mK]//g'" in body, INSTALLER
    assert "chown root:www-data" in body, INSTALLER
    assert "chmod 640" in body, INSTALLER
