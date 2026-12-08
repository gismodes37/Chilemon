"""Contract tests for the node-link configuration the WebRTC bridge needs.

The Android companion links the local node to a remote one through the bridge,
which runs Asterisk CLI commands over AMI (spec S11). Two install-time facts
have to hold or the feature silently degrades on a real node:

1. The bridge must receive ``NODE_WHITELIST`` from the systemd env file, the
   same allow-list ``config/app.php`` enforces for the dashboard. An unset
   variable means "allow every node", which is what the PHP side does too.
2. The app talks to ``ws://<pi>:9091/ws`` directly, so TCP 9091 must be open in
   firewalld on ASL3. Apache only proxies ``/ws``; the direct port is what the
   phone uses, and it was previously opened by hand on the live node.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "install" / "install_chilemon.sh"
BRIDGE_SERVER = ROOT / "app" / "Services" / "WebRTCBridge" / "server.py"


def test_installer_env_file_carries_node_whitelist():
    text = INSTALLER.read_text(encoding="utf-8")
    assert "NODE_WHITELIST=" in text, "env template must define NODE_WHITELIST"


def test_installer_syncs_node_whitelist_on_update():
    text = INSTALLER.read_text(encoding="utf-8")
    # The key must exist after an update, but a whitelist the operator filled in
    # by hand must never be wiped by reinstalling.
    assert "grep -q '^NODE_WHITELIST=' \"$DEFAULT_ENV_FILE\"" in text


def test_installer_opens_bridge_port_for_the_phone_app():
    text = INSTALLER.read_text(encoding="utf-8")
    assert "firewall-cmd" in text, "installer must open the bridge port for the Android app"
    # Port comes from the same WEBRTC_PORT the service uses, defaulting to 9091.
    assert 'port="${WEBRTC_PORT:-9091}"' in text
    assert '--add-port="${port}/tcp"' in text
    # Idempotent: a second run must not error on an already-open port.
    assert '--query-port="${port}/tcp"' in text


def test_bridge_reads_whitelist_from_environment():
    text = BRIDGE_SERVER.read_text(encoding="utf-8")
    assert '_env_str("NODE_WHITELIST"' in text
