"""Distill: no one-sided accent stripes and no cards nested inside cards."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8", errors="replace")
DASHBOARD = (ROOT / "public" / "views" / "dashboard.php").read_text(encoding="utf-8", errors="replace")


def test_no_side_stripe_borders() -> None:
    stripes = re.findall(r"border-(?:left|right|inline-start|inline-end):\s*[2-9]px solid[^;]*;", CSS)
    assert not stripes, stripes


def test_system_info_stats_are_not_nested_cards() -> None:
    assert "card h-100 system-card" not in DASHBOARD
    assert DASHBOARD.count('class="h-100 system-stat"') == 4
