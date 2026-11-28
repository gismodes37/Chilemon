"""The PTT control is a bottom dock that reserves its own space.

As a floating card it covered the node filter and table actions (desktop)
and the quick-connect button (mobile).
"""

import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[2] / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)


def test_page_reserves_the_dock_height() -> None:
    assert re.search(r"body:has\(#ptt-widget\)\s*\{\s*padding-bottom:\s*calc\(var\(--cm-ptt-dock-height\)", CSS)


def test_dock_spans_the_bottom_edge() -> None:
    dock = re.findall(r"\n\.ptt-widget\s*\{([^}]*)\}", CSS)[-1]
    for rule in ("left: 0", "right: 0", "bottom: 0", "flex-direction: row"):
        assert rule in dock


def test_dock_height_is_fixed_and_declared_once() -> None:
    blocks = re.findall(r"\n\.ptt-widget\s*\{([^}]*)\}", CSS)
    assert len(blocks) == 1, "dock rules must live in a single .ptt-widget block"
    assert "height: var(--cm-ptt-dock-height)" in blocks[0]
    assert "flex-wrap: nowrap" in blocks[0]


def test_long_status_text_is_truncated_not_wrapped() -> None:
    status = re.search(r"\n\.ptt-status-text\s*\{([^}]*)\}", CSS).group(1)
    for rule in ("white-space: nowrap", "overflow: hidden", "text-overflow: ellipsis"):
        assert rule in status
