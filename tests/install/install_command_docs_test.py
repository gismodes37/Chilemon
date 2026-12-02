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
WHEEL_DOCS = (
    ROOT / "README.md",
    ROOT / "README_ES.md",
)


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


def _prompt_lines():
    """Every `read -r ... -p "..."` prompt in the installer."""
    text = INSTALLER.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("read -r") and '-p "' in stripped:
            yield stripped


def test_installer_prompts_enable_readline_so_arrows_edit_the_text():
    # Without `-e`, bash reads in canonical mode: an arrow key is inserted as a
    # literal escape sequence (^[[D) instead of moving the cursor, so the
    # operator cannot go back and fix a typo in the descriptive text.
    editable = [line for line in _prompt_lines() if "-s" not in line.split('-p "')[0]]
    assert editable, INSTALLER
    for line in editable:
        assert "read -r -e -p" in line, line


def test_installer_has_no_unattended_password_prompt():
    # El instalador nuevo no pide la clave AMI por teclado: la lee de
    # /etc/asterisk/manager.conf mediante detect_ami_secret. No hay prompt
    # `-s` que pueda ecolear el secreto.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    # Buscar cualquier prompt de clave que tenga -s (silent); debería haber ninguno.
    import re
    prompt_lines = [l for l in script.splitlines() if re.match(r'.*-s.*-p', l)]
    assert not prompt_lines, INSTALLER


def test_installer_uses_node_detection_for_ami():
    # Las credenciales AMI vienen del manager.conf, no del operador.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "detect_ami_secret" in script, INSTALLER


def test_installer_has_no_tmux_and_no_prompts():
    # El instalador nuevo no usa tmux ni hace preguntas: detecta todo del nodo.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    # No debe haber referencias a tmux en el nuevo instalador
    assert "${TMUX}" not in script, INSTALLER
    # No debe haber prompts `read -r -p` (con o sin -e)
    import re
    prompt_lines = [l for l in script.splitlines() if re.match(r'^\s*read -r\s', l)]
    assert not any('-p "' in p for p in prompt_lines), INSTALLER
    # Debe tener funciones de detección de nodo
    assert "detect_local_node" in script, INSTALLER
    assert "detect_ami_secret" in script, INSTALLER


def test_installer_uses_node_detection_for_ami():
    # Las credenciales AMI vienen del manager.conf, no del operador.
    script = INSTALLER.read_text(encoding="utf-8", errors="replace")
    assert "detect_ami_secret" in script, INSTALLER


def _installer_function(name):
    lines = INSTALLER.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{name}() {{"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
    return lines[start : end + 1]


def test_final_banner_ends_with_the_access_data():
    # The panel is frozen and does not scroll, so only the last screen is
    # readable. The data the operator needs (address, web user, password) must be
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


def test_docs_no_longer_claim_the_mouse_wheel_cannot_scroll():
    for doc in WHEEL_DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert "mouse wheel and the arrow keys do not scroll" not in text, doc
        assert "rueda del mouse y las flechas no scrollean" not in text, doc


def test_docs_describe_the_mouse_wheel_as_scrolling_the_panel():
    for doc in WHEEL_DOCS:
        text = doc.read_text(encoding="utf-8", errors="replace")
        assert ("mouse wheel scrolls" in text) or ("rueda del mouse scrollea" in text), doc
