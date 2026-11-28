"""P2 contract: component colors live in tokens, and views carry no inline styles.

Run: pytest tests/ui/audit_tokens_test.py -q
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)

VIEWS = (
    "public/admin.php",
    "public/views/dashboard.php",
    "public/views/partials/header.php",
)


def test_views_carry_no_inline_color_styles() -> None:
    """Colors are classes and tokens now; inline styles keep only dynamic values."""
    for page in VIEWS:
        text = (ROOT / page).read_text(encoding="utf-8", errors="replace")
        for attr in re.findall(r'style="([^"]*)"', text):
            assert "#" not in attr, f"{page} keeps an inline color: {attr}"


def test_former_rule_literals_are_tokens_now() -> None:
    """Colors that used to be rule literals are component tokens now."""
    assert "background-color: var(--cm-badge-tx-bg) !important;" in CSS
    assert "background: var(--cm-viz-surface) !important;" in CSS
    assert "color: var(--cm-viz-label);" in CSS
    assert (
        "background: linear-gradient(90deg, var(--asl-green), "
        "var(--asl-yellow), var(--asl-red));" in CSS
    )


def test_every_cm_token_consumed_is_defined() -> None:
    """A renamed component token must not leave a dangling var() reference."""
    used = set(re.findall(r"var\((--cm-[a-z0-9-]+)", CSS))
    defined = set(re.findall(r"(--cm-[a-z0-9-]+)\s*:", CSS))
    assert used <= defined, sorted(used - defined)


def test_stylesheet_blocks_balance() -> None:
    """A refactor must not leave an unclosed rule or comment."""
    assert CSS.count("{") == CSS.count("}")
    assert CSS.count("/*") == CSS.count("*/")


def test_js_toggled_visibility_uses_a_class() -> None:
    """Fav pagination and the geocoding spinner hide through .is-hidden."""
    assert ".is-hidden { display: none !important; }" in CSS
    js = (ROOT / "public" / "assets" / "js" / "dashboard.js").read_text(
        encoding="utf-8", errors="replace"
    )
    assert 'container.classList.add("is-hidden")' in js
    assert 'container.classList.remove("is-hidden")' in js
