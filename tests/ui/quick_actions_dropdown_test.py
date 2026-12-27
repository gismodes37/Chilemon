"""The quick-access dropdowns must paint above the spectrum visualizer.

The quick-access card uses .hover-lift, whose :hover transform creates a
stacking context. That traps the Bootstrap .dropdown-menu (z-index: 1000)
inside the card, so the next sibling in the DOM — the audio visualizer card —
painted over the open menu and hid its options. The card must be a positioned
stacking context above its siblings, and the visualizer must not climb above
it with a z-index of its own.

Run with: python -m pytest tests/ui/quick_actions_dropdown_test.py -v
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)


def _rule(selector: str) -> str:
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert match, f"selector {selector} missing from dashboard.css"
    return match.group(1)


def test_quick_access_card_is_a_stacking_context_above_its_siblings() -> None:
    body = _rule(".acceso-rapido")
    assert "position: relative" in body, (
        ".acceso-rapido must be positioned so its z-index applies and the "
        "open dropdown menu is not trapped under the visualizer"
    )
    zindex = re.search(r"z-index:\s*(-?\d+)", body)
    assert zindex, ".acceso-rapido must set an explicit z-index"
    assert int(zindex.group(1)) >= 1, ".acceso-rapido z-index must beat in-flow siblings"


def test_visualizer_card_does_not_climb_above_the_quick_access_card() -> None:
    body = _rule(".audio-visualizer-card")
    zindex = re.search(r"z-index:\s*(-?\d+)", body)
    assert zindex is None or int(zindex.group(1)) < 1, (
        ".audio-visualizer-card must not set z-index >= 1 or it would cover "
        "the open quick-access dropdown menu again"
    )


def test_hover_lift_keeps_the_transform_that_requires_the_fix() -> None:
    # The lift is intentional; the fix must not silently remove it.
    body = _rule(".hover-lift:hover")
    assert "transform: translateY(-2px)" in body
