"""Contract tests for the quick-access panels on the dashboard.

The "Accesos rapidos" and "Conexion rapida" panels used to carry a flat
left border (--asl-skyblue / --asl-green) that blended into the green
allstar page background. They must now paint a Chile-flag gradient stripe
and share the lift-on-hover animation that .system-card already has (the
Nodos ASL Monitoreados card was missing it too). PHP and a browser are
unavailable locally, so these checks pin the static contract.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = (ROOT / "public" / "views" / "dashboard.php").read_text(
    encoding="utf-8", errors="replace"
)
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)


def _rule(pattern: str) -> str:
    match = re.search(pattern + r"\s*\{([^{}]*)\}", CSS)
    assert match, f"missing CSS rule for {pattern}"
    return match.group(1)


def test_panels_and_node_card_carry_hover_lift() -> None:
    assert '<div class="acceso-rapido hover-lift">' in DASHBOARD
    assert '<div class="control-panel hover-lift">' in DASHBOARD
    assert '<div class="card shadow-sm hover-lift">' in DASHBOARD


def test_hover_lift_repeats_the_system_card_animation() -> None:
    lift = _rule(r"\.hover-lift:hover")
    assert "translateY(-2px)" in lift
    assert "0 5px 15px rgba(0,0,0,0.1)" in lift

    # The bottom system cards already animate; they must keep the lift.
    system = _rule(r"\.system-card:hover")
    assert "translateY(-2px)" in system


def test_panel_accent_stripe_is_a_contrasting_gradient() -> None:
    # The stripe is a 4px gradient background layer so the panel's own
    # border-radius clips it; a flat border-left blended into the green
    # allstar page background.
    for cls in ("acceso-rapido", "control-panel"):
        base = _rule(rf"\.{cls}")
        assert "border-left" not in base, f"{cls} still uses the flat border"
        assert "linear-gradient" in base, f"{cls} is missing the accent stripe"
        assert "var(--chile-blue)" in base
        assert "var(--chile-red)" in base
        assert "/ 4px 100%" in base, f"{cls} stripe must be 4px wide"
