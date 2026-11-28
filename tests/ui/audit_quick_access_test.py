"""Quick access links share one neutral style; color is reserved for status."""

import re
from pathlib import Path

VIEW = (Path(__file__).resolve().parents[2] / "public" / "views" / "dashboard.php").read_text(
    encoding="utf-8", errors="replace"
)


def quick_access_block() -> str:
    start = VIEW.index('<div class="acceso-rapido">')
    return VIEW[start:VIEW.index('<div class="card audio-visualizer-card', start)]


def test_quick_access_buttons_use_one_neutral_style() -> None:
    variants = re.findall(r'class="btn (btn-outline-[a-z]+)', quick_access_block())
    assert len(variants) == 8, variants
    assert set(variants) == {"btn-outline-secondary"}, set(variants)
