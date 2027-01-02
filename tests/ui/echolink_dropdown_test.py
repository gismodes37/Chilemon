"""The EchoLink quick access is a dropdown: account modal plus public lookups.

Run with: python -m pytest tests/ui/echolink_dropdown_test.py -v
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
VIEW = (ROOT / "public/views/dashboard.php").read_text(encoding="utf-8")
CSS = (ROOT / "public/assets/css/dashboard.css").read_text(encoding="utf-8")
ADMIN_BLOCK = re.compile(
    r"<\?php if \(\\App\\Auth\\Auth::isAdmin\(\)\): \?>.*?<\?php endif; \?>", re.S
)


def _dropdown() -> str:
    match = re.search(
        r"<!-- EchoLink Dropdown Inicio -->(.*?)<!-- EchoLink Dropdown Fin -->", VIEW, re.S
    )
    assert match, "EchoLink dropdown missing from the quick-access card"
    return match.group(1)


def test_button_toggles_a_dropdown() -> None:
    button = re.search(r"<button[^>]*id=\"btn-echolink\"[^>]*>", _dropdown())
    assert button
    assert 'data-bs-toggle="dropdown"' in button.group(0)
    assert "btn-echolink" in re.search(r'class="([^"]*)"', button.group(0)).group(1).split()


def test_account_modal_entry_is_admin_only() -> None:
    dropdown = _dropdown()
    assert 'data-bs-target="#echolinkModal"' in dropdown
    assert "#echolinkModal" not in ADMIN_BLOCK.sub("", dropdown)


def test_public_lookups_open_in_a_new_tab_for_every_user() -> None:
    public = ADMIN_BLOCK.sub("", _dropdown())
    for url, label in (
        ("https://www.echolink.org/validation/node_lookup.jsp", "Node Number Lookup"),
        ("https://echolink.org/logins.jsp", "Current Logins"),
    ):
        link = re.search(rf'<a[^>]*href="{re.escape(url)}"[^>]*>(.*?)</a>', public, re.S)
        assert link, url
        assert label in link.group(1)
        assert 'target="_blank" rel="noopener noreferrer"' in link.group(0)


def test_button_uses_the_requested_color() -> None:
    rule = re.search(r"\.btn-echolink\s*\{([^}]*)\}", CSS)
    assert rule
    assert "--bs-btn-bg: #8E39FE" in rule.group(1)


def test_external_links_never_replace_the_panel() -> None:
    weather = (ROOT / "public/assets/js/weather.js").read_text(encoding="utf-8")
    links = re.findall(r'<a\b[^>]*href="https?://[^>]*>', VIEW + weather)
    assert links
    assert [link for link in links if 'target="_blank"' not in link] == []
