"""Contract tests for the official one-line install command published in the repo."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    ROOT / "README.md",
    ROOT / "README_ES.md",
    ROOT / "docs" / "index.html",
    ROOT / "docs" / "index_en.html",
)

BOOTSTRAP_URL = "https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh"
TMUX_INSTALL = "sudo apt-get install -y -qq tmux"
TMUX_SESSION = (
    "tmux new-session -A -s chilemon 'sudo bash /tmp/bootstrap.sh; echo; "
    'printf "Press Enter to close this panel... "; stty -echo; read _; stty echo\''
)
REATTACH = "tmux attach -t chilemon"
PANEL_HOLD = "read _;"
SUMMARY_PATH = "/opt/chilemon/logs/install-summary.txt"
SUMMARY_DOCS = (
    ROOT / "README.md",
    ROOT / "README_ES.md",
    ROOT / "docs" / "PROTOCOLO_PRUEBAS_CHILEMON.md",
)
INSTALLER = ROOT / "install" / "install_chilemon.sh"


def test_all_official_docs_publish_the_tmux_install_command():
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert BOOTSTRAP_URL in text, doc
        assert TMUX_INSTALL in text, doc
        assert TMUX_SESSION in text, doc


def test_all_official_docs_explain_how_to_reattach_after_a_disconnect():
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert REATTACH in text, doc


def test_no_official_doc_publishes_the_unguarded_command():
    bare = f"curl -fsSL {BOOTSTRAP_URL} -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh"
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert bare not in text, doc


def test_official_install_command_keeps_the_final_output_visible():
    # tmux destroys the alternate screen when the session's command exits, so a
    # bare `sudo bash /tmp/bootstrap.sh` erases the install banner (URL, web user,
    # recovery commands) before the operator can read it. The documented command
    # must hold the panel open until the operator presses Enter.
    assert PANEL_HOLD in TMUX_SESSION


def test_installer_persists_the_summary_outside_the_panel():
    # Holding the panel open is not enough: the operator still has to scroll
    # inside tmux, and pressing Enter erases everything. The installer must
    # write the summary to disk so it survives the session.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "install-summary.txt" in script, INSTALLER


def test_docs_explain_how_to_recover_the_summary_after_the_panel_closes():
    for doc in SUMMARY_DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert SUMMARY_PATH in text, doc
