"""Modal text and close button must follow the modal background, not the page.

Modals stay dark in the clasico light mode and turn light in the allstar and
obsidian light modes, so page-level Bootstrap colors are unreadable on them.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8")

WHITE_ICON = "invert(1) brightness(2)"
DARK_ICON = "none"


def _block(selector: str) -> str:
    match = re.search(r"(?:^|\})[^{}]*?" + re.escape(selector) + r"\s*\{([^{}]*)\}", CSS)
    assert match, f"missing CSS block for {selector}"
    return match.group(1)


def _close_filter(selector: str) -> str:
    match = re.search(r"--cm-modal-close-filter:\s*([^;]+);", _block(selector))
    assert match, f"{selector} does not define the close button filter"
    return match.group(1).strip()


def test_close_button_contrasts_with_each_modal_background() -> None:
    assert "filter: var(--cm-modal-close-filter);" in _block(".modal-header .btn-close")
    assert _close_filter(":root") == WHITE_ICON
    assert _close_filter('[data-skin="obsidian"][data-bs-theme="light"]') == DARK_ICON
    assert _close_filter('[data-skin="obsidian"][data-bs-theme="dark"]') == WHITE_ICON
    assert _close_filter('[data-skin="allstar"]') == DARK_ICON
    assert _close_filter('[data-skin="allstar"][data-bs-theme="dark"]') == WHITE_ICON


def test_help_text_and_placeholders_use_the_modal_color() -> None:
    for selector in (".modal .form-text", ".modal .form-control::placeholder"):
        rule = re.search(re.escape(selector) + r"[^{}]*\{([^{}]*)\}", CSS)
        assert rule, f"missing rule for {selector}"
        assert "color: var(--cm-modal-muted);" in rule.group(1)
