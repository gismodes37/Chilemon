"""Contract tests for the [radio-ptt] dialplan the WebRTC bridge originates into.

The bridge daemon issues an AMI Originate with Context=radio-ptt, Exten=<node>,
Priority=1. Asterisk validates that extension before dialing, so a missing
[radio-ptt] context rejects every Originate with "Extension does not exist" and
PTT never creates a channel. The installer must therefore create the context,
and it must use Simplex Dumb Phone mode (option S): the bridge keys on DTMF "*"
and unkeys on "#" (server.py _ptt_key/_ptt_unkey), which is exactly what S mode
expects. Option P (Phone Control) requires phone_functions + cop,6 and would not
key on a bare "*".
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "install" / "asterisk" / "extensions-ptt.conf"
INSTALLER = ROOT / "install" / "install_chilemon.sh"
RPT_TEMPLATE = ROOT / "install" / "asterisk" / "rpt.conf"


def test_radio_ptt_template_exists():
    assert TEMPLATE.is_file(), f"missing dialplan template: {TEMPLATE}"


def test_radio_ptt_template_declares_context_and_simplex_option():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "[radio-ptt]" in text
    # Local node substituted by the installer; 'S' = Simplex Dumb Phone Control.
    assert "rpt(__LOCAL_NODE__|S)" in text
    # P requires phone_functions + cop,6; the bridge keys with bare DTMF '*'.
    assert "|P)" not in text


def test_installer_wires_radio_ptt_context():
    text = INSTALLER.read_text(encoding="utf-8")
    assert "INSTALL_EXTENSIONS_PTT=" in text
    assert "[radio-ptt]" in text
    # Idempotent: the installer must guard the append with a grep check.
    assert "grep -q '^\\[radio-ptt\\]'" in text


def test_rpt_template_documents_simplex_option_not_phone_option():
    text = RPT_TEMPLATE.read_text(encoding="utf-8")
    assert "rpt(NODE|S)" in text
    assert "rpt(NODE|P)" not in text
