"""Polish pass: favicon on every layout, readable RX badge, themed code color."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "public" / "assets" / "css" / "dashboard.css").read_text(encoding="utf-8", errors="replace")


def test_every_layout_declares_the_favicon() -> None:
    for page in ("public/views/partials/head.php", "public/admin.php", "app/Views/auth/login.view.php"):
        text = (ROOT / page).read_text(encoding="utf-8", errors="replace")
        assert '/assets/favicon/favicon.ico">' in text and 'rel="icon"' in text, page
    assert (ROOT / "public/assets/favicon/favicon.ico").is_file()


def test_rx_badge_uses_the_readable_green() -> None:
    assert ".badge-activity-rx { background-color: #1e7e34 !important; }" in CSS


def test_light_theme_code_color_meets_contrast() -> None:
    assert '[data-bs-theme="light"] { --bs-code-color: #c2185b; }' in CSS
