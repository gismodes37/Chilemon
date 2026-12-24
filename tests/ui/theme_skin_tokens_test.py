"""Contract tests for skin token data.

The browser and PHP runtime are unavailable locally, so these checks pin the
CSS contract instead of pixels: the obsidian skin is a token override only,
and the clasico defaults keep their existing computed values.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(
    encoding="utf-8", errors="replace"
)


def _block(selector_pattern: str) -> str:
    match = re.search(selector_pattern + r"\s*\{([^{}]*)\}", CSS)
    assert match, f"missing CSS block for {selector_pattern}"
    return match.group(1)


def _declarations(block: str) -> dict[str, str]:
    return {
        prop.strip(): value.strip()
        for prop, value in re.findall(r"(--[\w-]+|color-scheme)\s*:\s*([^;]+);", block)
    }


def test_obsidian_defines_near_black_token_layer() -> None:
    tokens = _declarations(_block(r'\[data-skin="obsidian"\]'))

    assert tokens.get("color-scheme") == "dark"
    assert tokens.get("--bs-body-bg") == "#0b0d10"
    assert tokens.get("--bs-body-color") == "#e6e9ef"
    assert tokens.get("--bs-secondary-bg") == "#161a20"
    assert tokens.get("--bs-tertiary-bg") == "#1b2028"
    assert tokens.get("--bs-border-color") == "#2b323c"
    assert tokens.get("--bs-primary") == "#5b9cff"
    assert tokens.get("--chile-blue") == "#10151f"
    assert tokens.get("--chile-red") == "#ff4d5a"
    assert tokens.get("--cm-header-deep") == "#05070a"
    assert tokens.get("--cm-modal-bg") == "rgba(8, 10, 14, 0.92)"


def test_obsidian_light_mode_defines_a_light_layer() -> None:
    tokens = _declarations(
        _block(r'\[data-skin="obsidian"\]\[data-bs-theme="light"\]')
    )
    dark_tokens = _declarations(
        _block(r'\[data-skin="obsidian"\]\[data-bs-theme="dark"\]')
    )

    assert tokens.get("color-scheme") == "light"
    assert tokens.get("--bs-body-bg") == "#f4f7fb"
    assert tokens.get("--bs-body-color") == "#17202c"
    assert tokens.get("--cm-modal-bg") == "rgba(244, 247, 251, 0.96)"
    assert tokens.get("--cm-modal-fg") == "#17202c"
    assert tokens.get("--bs-body-bg") != dark_tokens.get("--bs-body-bg")


def test_obsidian_dark_mode_refines_the_same_tokens() -> None:
    tokens = _declarations(
        _block(r'\[data-skin="obsidian"\]\[data-bs-theme="dark"\]')
    )

    assert tokens.get("--bs-body-bg") == "#050608"
    assert tokens.get("--bs-body-color") == "#f2f5fa"
    assert tokens.get("--bs-secondary-bg") == "#101318"
    assert tokens.get("--bs-tertiary-bg") == "#15191f"
    assert tokens.get("--cm-modal-bg") == "rgba(3, 4, 6, 0.94)"


def test_obsidian_blocks_contain_tokens_only() -> None:
    selectors = (
        r'\[data-skin="obsidian"\]',
        r'\[data-skin="obsidian"\]\[data-bs-theme="dark"\]',
    )

    for selector in selectors:
        for line in _block(selector).splitlines():
            declaration = line.strip()
            if not declaration or declaration.startswith("/*"):
                continue
            prop = declaration.split(":", 1)[0].strip()
            assert prop.startswith("--") or prop == "color-scheme", declaration


def test_clasico_keeps_existing_token_values() -> None:
    tokens = _declarations(_block(r":root"))

    expected = {
        "--asl-green": "#28a745",
        "--asl-blue": "#007bff",
        "--asl-red": "#dc3545",
        "--asl-yellow": "#ffc107",
        "--asl-dark": "#343a40",
        "--asl-skyblue": "#17a2b8",
        "--asl-lime": "#6FAE1E",
        "--asl-green-dark": "#218838",
        "--chile-blue": "#0039A6",
        "--chile-red": "#D52B1E",
        "--cm-header-deep": "#00155a",
        "--cm-modal-bg": "rgba(4, 18, 85, 0.88)",
        "--cm-modal-border": "rgba(255, 255, 255, 0.22)",
        "--cm-modal-header-bg": "rgba(0, 0, 0, 0.22)",
    }

    for token, value in expected.items():
        assert tokens.get(token) == value, token


def test_modal_and_header_colors_are_tokenized() -> None:
    assert "background: var(--cm-modal-bg)" in CSS
    assert "border: 1px solid var(--cm-modal-border)" in CSS
    assert "background: var(--cm-modal-header-bg)" in CSS
    assert "border-bottom: 1px solid var(--cm-modal-header-border)" in CSS
    assert re.search(
        r"background:\s*linear-gradient\(\s*90deg,\s*"
        r"var\(--cm-header-overlay-start\),\s*"
        r"var\(--cm-header-overlay-end\)\s*\)",
        CSS,
    )


def test_allstar_defines_asl3_light_token_layer() -> None:
    tokens = _declarations(_block(r'\[data-skin="allstar"\]'))

    assert tokens.get("color-scheme") == "light"
    assert tokens.get("--bs-body-bg") == "#659f1b"
    assert tokens.get("--bs-body-color") == "#000000"
    assert tokens.get("--bs-secondary-color") == "#0e260e"
    assert tokens.get("--bs-secondary-bg") == "#292929"
    assert tokens.get("--bs-primary") == "#1e6b1e"
    assert tokens.get("--bs-link-color") == "#000000"
    assert tokens.get("--asl-blue") == "#59981a"


def test_allstar_light_mode_pins_the_asl3_spec_colors() -> None:
    light = _declarations(
        _block(r'\[data-skin="allstar"\]\[data-bs-theme="light"\]')
    )
    dark = _declarations(
        _block(r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]')
    )

    assert light.get("--bs-body-bg") == "#659f1b"
    assert light.get("--bs-body-color") == "#000000"
    assert light.get("--bs-secondary-bg") == "#292929"
    assert light.get("--bs-body-bg") != dark.get("--bs-body-bg")


def test_allstar_dark_mode_uses_green_black_surface_and_lime_links() -> None:
    tokens = _declarations(
        _block(r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]')
    )

    assert tokens.get("color-scheme") == "dark"
    # The dark theme keeps the ASL green identity instead of cloning the
    # classic neutral gray: a near-black green page with green-tinted
    # surfaces layered on top of it.
    assert tokens.get("--bs-body-bg") == "#0b140b"
    assert tokens.get("--bs-body-color") == "#f2f7f2"
    assert tokens.get("--bs-secondary-bg") == "#162416"
    assert tokens.get("--bs-link-color") == "#76b900"
    assert tokens.get("--asl-green") == "#59981a"


def test_allstar_leaves_the_header_to_clasico() -> None:
    # The header (gradient, bottom line and image overlay) must keep the
    # classic ChileMon look in both modes: allstar does not override it.
    header_tokens = (
        "--chile-blue",
        "--chile-red",
        "--cm-header-deep",
        "--cm-header-overlay-start",
        "--cm-header-overlay-end",
    )
    selectors = (
        r'\[data-skin="allstar"\]',
        r'\[data-skin="allstar"\]\[data-bs-theme="light"\]',
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]',
    )

    for selector in selectors:
        tokens = _declarations(_block(selector))
        for token in header_tokens:
            assert token not in tokens, f"{token} must not be overridden in {selector}"

    root = _declarations(_block(r":root"))
    assert root.get("--chile-blue") == "#0039A6"
    assert root.get("--chile-red") == "#D52B1E"
    assert root.get("--cm-header-deep") == "#00155a"
    assert root.get("--cm-header-overlay-start") == "rgba(4, 18, 85, .92)"
    assert root.get("--cm-header-overlay-end") == "rgba(4, 18, 85, .75)"


def test_allstar_paints_table_cells_gray_with_light_text() -> None:
    # Bootstrap re-declares --bs-table-bg on the table element itself, so
    # the gray surface has to be a selector rule scoped to the skin.
    cell_rule = re.search(
        r'\[data-skin="allstar"\]\s+\.table > :not\(caption\) > \* > \*\s*\{'
        r"([^{}]*)\}",
        CSS,
    )
    assert cell_rule, "missing allstar table cell rule"
    assert "background-color: #292929" in cell_rule.group(1)
    assert "color: #f8ffff" in cell_rule.group(1)

    # Muted copy, hover feedback and the node link stay readable on gray.
    assert '[data-skin="allstar"] .table .text-muted' in CSS
    assert "background-color: #252525" in CSS
    assert '[data-skin="allstar"] .supermon-table .btn-link' in CSS


def test_allstar_grays_the_dashboard_boxes_with_white_titles() -> None:
    boxes = re.search(
        r'\[data-skin="allstar"\]\s+\.acceso-rapido,\s*'
        r'\[data-skin="allstar"\]\s+\.control-panel,\s*'
        r'\[data-skin="allstar"\]\s+\.system-card\s*\{([^{}]*)\}',
        CSS,
    )
    assert boxes, "missing allstar gray box rule"
    assert "background-color: #292929" in boxes.group(1)
    assert "color: #f8ffff" in boxes.group(1)

    titles = re.search(
        r'\[data-skin="allstar"\]\s+\.acceso-rapido h5,\s*'
        r'\[data-skin="allstar"\]\s+\.control-panel h5,\s*'
        r'\[data-skin="allstar"\]\s+\.system-card \.card-header,\s*'
        r'\[data-skin="allstar"\]\s+\.system-card \.card-title\s*\{'
        r"([^{}]*)\}",
        CSS,
    )
    assert titles, "missing allstar white title rule"
    assert "color: #ffffff" in titles.group(1)

    # Readable copy on the gray surface: muted labels, temperature
    # readings and the light code chips in light mode.
    assert '[data-skin="allstar"] .control-panel .text-muted' in CSS
    assert '[data-skin="allstar"] .temp-low' in CSS
    assert '[data-skin="allstar"][data-bs-theme="light"] .code-ip' in CSS


def test_allstar_whitens_titles_inside_card_headers() -> None:
    # Headings inside a card header need their own white rule: a direct
    # h* rule anywhere in the cascade beats the color inherited from the
    # header div, so inheritance alone leaves them dark.
    pattern = "".join(
        rf'\[data-skin="allstar"\]\s+\.card-header h{level},\s*'
        for level in range(1, 6)
    ) + r'\[data-skin="allstar"\]\s+\.card-header h6\s*\{([^{}]*)\}'
    rule = re.search(pattern, CSS)
    assert rule, "missing allstar card-header heading rule"
    assert "color: #ffffff" in rule.group(1)


def test_allstar_light_unifies_headers_on_dark_gray() -> None:
    # AllStar light paints every card header and table header on the
    # Bootstrap dark gray #212529: the system-info card used to keep the
    # .bg-info utility (celeste) while the other headers inherited the
    # light surface. The card rule needs !important to beat .bg-info.
    card = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="light"\]\s+\.card-header\s*\{'
        r"([^{}]*)\}",
        CSS,
    )
    assert card, "missing allstar light card-header rule"
    assert "background-color: #212529" in card.group(1)
    assert "!important" in card.group(1)
    assert "color: #f8ffff" in card.group(1)

    table = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="light"\]\s+\.table thead th\s*\{'
        r"([^{}]*)\}",
        CSS,
    )
    assert table, "missing allstar light table header rule"
    assert "background-color: #212529" in table.group(1)


def test_allstar_light_body_keeps_a_subtle_satin_sheen() -> None:
    # The ASL green stays the solid --bs-body-bg token; the satin is an
    # extra background-image layer (soft white sheen band from the
    # upper-left, faint black depth toward the bottom) so the
    # background-color cascade is untouched.
    match = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="light"\]\s+body\s*\{([^{}]*)\}',
        CSS,
    )
    assert match, "missing allstar light body satin rule"
    rule = match.group(1)
    assert "background-image" in rule
    assert "linear-gradient" in rule
    assert "rgba(255, 255, 255, 0." in rule, "missing the white sheen stop"
    assert "rgba(0, 0, 0, 0." in rule, "missing the depth stop"
    # The user asked for a satin that does not strain the eyes: both
    # layers must stay under the subtle ceiling.
    sheen = [float(a) for a in re.findall(r"rgba\(255, 255, 255, ([0-9.]+)\)", rule)]
    depth = [float(a) for a in re.findall(r"rgba\(0, 0, 0, ([0-9.]+)\)", rule)]
    assert sheen and max(sheen) <= 0.10, f"sheen too strong: {max(sheen)}"
    assert depth and max(depth) <= 0.06, f"depth too strong: {max(depth)}"
    assert not re.search(r"\bbackground\s*:", rule), (
        "a background shorthand would reset background-color to transparent"
    )


def test_allstar_dark_boxes_and_tables_share_the_green_surface() -> None:
    # The base allstar rule paints boxes and table cells gray in both
    # modes; the dark scope overrides them with the green surface token so
    # the dark theme stops being a clone of the classic gray one.
    boxes = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.acceso-rapido,\s*'
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.control-panel,\s*'
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.system-card\s*\{([^{}]*)\}',
        CSS,
    )
    assert boxes, "missing allstar dark box rule"
    assert "background-color: var(--bs-secondary-bg)" in boxes.group(1)

    cells = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+'
        r"\.table > :not\(caption\) > \* > \*\s*\{([^{}]*)\}",
        CSS,
    )
    assert cells, "missing allstar dark table cell rule"
    assert "background-color: var(--bs-secondary-bg)" in cells.group(1)

    hover = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+'
        r"\.table > tbody > tr:hover > \*\s*\{([^{}]*)\}",
        CSS,
    )
    assert hover, "missing allstar dark table hover rule"
    assert "background-color: #1c2e1a" in hover.group(1)


def test_allstar_dark_card_headers_unify_away_from_celeste() -> None:
    # The system-info card header kept the celeste .bg-info utility in
    # dark mode (the light fix was scoped to light only). The dark rule
    # unifies every card header on a green darker than the box surface,
    # mirroring the light relation (#212529 over #292929); !important
    # beats the .bg-info/.bg-dark utilities the same way as in light.
    header = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.card-header\s*\{([^{}]*)\}',
        CSS,
    )
    assert header, "missing allstar dark card-header rule"
    assert "background-color: #101c0f" in header.group(1)
    assert "!important" in header.group(1)
    assert "color: #f8ffff" in header.group(1)


def test_allstar_dark_body_saturates_with_lime_halo() -> None:
    # Parity with the light satin: image-only layers over the solid
    # green-black body color — a neon lime halo from the upper-left plus a
    # faint white sheen. The ceilings keep it from becoming glare because
    # a near-black background shows glow much more strongly.
    match = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+body\s*\{([^{}]*)\}',
        CSS,
    )
    assert match, "missing allstar dark body satin rule"
    rule = match.group(1)
    assert "background-image" in rule
    lime = [float(a) for a in re.findall(r"rgba\(118, 185, 0, ([0-9.]+)\)", rule)]
    sheen = [float(a) for a in re.findall(r"rgba\(255, 255, 255, ([0-9.]+)\)", rule)]
    assert lime and max(lime) <= 0.06, f"lime halo too strong: {max(lime)}"
    assert sheen and max(sheen) <= 0.05, f"sheen too strong: {max(sheen)}"
    assert not re.search(r"\bbackground\s*:", rule), (
        "a background shorthand would reset background-color to transparent"
    )


def test_allstar_dark_hover_glow_is_visible_lime() -> None:
    # The shared lift shadow is black rgba(0,0,0,0.1): invisible over the
    # near-black dark background, so the hover would move without depth.
    # The dark scope repaints only the shadow with a lime glow; the lift
    # transform stays in the shared rules (this rule must also stay after
    # them so the first-match contract tests keep reading the base rule).
    match = re.search(
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.hover-lift:hover,'
        r'\s*\[data-skin="allstar"\]\[data-bs-theme="dark"\]\s+\.system-card:hover'
        r"\s*\{([^{}]*)\}",
        CSS,
    )
    assert match, "missing allstar dark hover glow rule"
    rule = match.group(1)
    glow = [float(a) for a in re.findall(r"rgba\(118, 185, 0, ([0-9.]+)\)", rule)]
    assert glow and max(glow) <= 0.30, f"glow too strong: {max(glow)}"
    assert "rgba(0, 0, 0" not in rule, "the black shadow stays invisible on dark"
    assert "translateY" not in rule, "the lift transform stays in the shared rules"


def test_allstar_blocks_contain_tokens_only() -> None:
    selectors = (
        r'\[data-skin="allstar"\]',
        r'\[data-skin="allstar"\]\[data-bs-theme="light"\]',
        r'\[data-skin="allstar"\]\[data-bs-theme="dark"\]',
    )

    for selector in selectors:
        for line in _block(selector).splitlines():
            declaration = line.strip()
            if not declaration or declaration.startswith("/*"):
                continue
            prop = declaration.split(":", 1)[0].strip()
            assert prop.startswith("--") or prop == "color-scheme", declaration
