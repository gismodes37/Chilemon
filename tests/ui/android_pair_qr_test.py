"""The pairing QR must be readable in every theme.

qrcode.js draws no quiet zone. On a dark modal the modules merge with the
background and no camera can read the code.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8")
DASHBOARD = (ROOT / "public" / "views" / "dashboard.php").read_text(encoding="utf-8")


def test_qr_has_a_white_quiet_zone_regardless_of_theme() -> None:
    match = re.search(
        r"#androidPairQr canvas,\s*#androidPairQr img\s*\{([^}]*)\}", CSS
    )
    assert match, "missing QR quiet zone rule"
    rule = match.group(1)
    assert re.search(r"background:\s*#fff;", rule)
    padding = re.search(r"padding:\s*(\d+)px;", rule)
    # 240 px over the 37 modules of this payload: 4 modules are 26 px.
    assert padding and int(padding.group(1)) >= 26
    assert 'id="androidPairQr"' in DASHBOARD
