"""Contract tests for the contrast pass of the UI audit (WCAG 1.4.3).

The ratios were measured in a browser; these pin the rules that produce them.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8", errors="replace")


def luminance(hex_color: str) -> float:
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_warning_and_info_badges_use_dark_text() -> None:
    assert re.search(r"\.badge\.bg-warning,\s*\.badge\.bg-info\s*\{\s*--bs-badge-color:\s*#000", CSS)
    assert ratio("#000000", "#ffc107") >= 4.5
    assert ratio("#000000", "#0dcaf0") >= 4.5


def test_outline_buttons_use_theme_emphasis_tokens() -> None:
    for variant in ("primary", "info", "warning", "success", "secondary", "danger"):
        assert f".btn-outline-{variant} {{ --bs-btn-color: var(--bs-{variant}-text-emphasis); }}" in CSS


def emphasis_tokens(selector_regex: str) -> dict[str, str]:
    """Reads the --bs-*-text-emphasis values declared for a selector block."""
    block = re.search(selector_regex + r"\s*\{([^}]*)\}", CSS, re.S)
    assert block, selector_regex
    return dict(re.findall(r"--bs-(\w+)-text-emphasis:\s*(#[0-9a-fA-F]{6})", block.group(1)))


def test_dark_surfaces_get_light_emphasis_tints() -> None:
    tokens = emphasis_tokens(r"\.supermon-header,\s*\.ptt-widget,\s*\.card-header\.bg-dark,\s*\.modal-content")
    assert set(tokens) == {"primary", "secondary", "success", "info", "warning", "danger"}
    header_navy = re.search(r"--cm-header-deep:\s*(#[0-9a-fA-F]{6})", CSS).group(1)
    # Header navy token, and the classic modal surface (rgba(4, 18, 85, .88) over the backdrop, measured #05124e).
    for name, color in tokens.items():
        for surface in (header_navy, "#05124e"):
            assert ratio(color, surface) >= 4.5, (name, color, surface)


def test_obsidian_light_modal_keeps_dark_tints() -> None:
    tokens = emphasis_tokens(r'\[data-skin="obsidian"\]\[data-bs-theme="light"\] \.modal-content')
    assert len(tokens) == 6
    for name, color in tokens.items():
        assert ratio(color, "#f4f7fb") >= 4.5, (name, color)


def test_connect_button_text_is_readable() -> None:
    connect_bg = re.findall(r"\.btn-connect \{ background: (#[0-9a-fA-F]{6}); \}", CSS)
    assert connect_bg, "the readable connect background override is missing"
    assert ratio("#ffffff", connect_bg[-1]) >= 4.5


def test_system_info_header_uses_text_bg_helper() -> None:
    view = (ROOT / "public" / "views" / "dashboard.php").read_text(encoding="utf-8", errors="replace")
    assert "card-header bg-info text-white" not in view
    assert "card-header text-bg-info" in view
