"""Asset loading: offline-safe vendors, cacheable app scripts, Leaflet on demand."""

import base64
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = (
    "public/views/partials/head.php",
    "public/views/partials/scripts.php",
    "public/admin.php",
    "app/Views/auth/login.view.php",
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def test_core_vendors_are_served_locally() -> None:
    for page in PAGES:
        assert "cdn.jsdelivr.net" not in read(page), page


def test_local_vendor_files_match_their_sri_hashes() -> None:
    expected = {"public/views/partials/head.php": 2, "public/views/partials/scripts.php": 1,
                "public/admin.php": 3, "app/Views/auth/login.view.php": 1}
    for page in PAGES:
        refs = re.findall(r'/(assets/lib/[^"?]+)"[^>]*integrity="(sha384-[^"]+)"', read(page))
        assert len(refs) == expected[page], f"{page}: {len(refs)} SRI-checked vendor refs"
        for path, sri in refs:
            digest = hashlib.sha384((ROOT / "public" / path).read_bytes()).digest()
            assert "sha384-" + base64.b64encode(digest).decode() == sri, path


def test_icon_fonts_are_shipped_next_to_their_stylesheet() -> None:
    css = read("public/assets/lib/bootstrap-icons/bootstrap-icons.min.css")
    fonts = re.findall(r'url\("(?:\./)?(fonts/[^"?]+)', css)
    assert len(fonts) == 2, fonts
    for font in fonts:
        assert (ROOT / "public/assets/lib/bootstrap-icons" / font).is_file(), font


def test_app_scripts_are_cacheable() -> None:
    assert "?v=<?= time() ?>" not in read("public/views/partials/scripts.php")


def test_leaflet_loads_only_with_the_map() -> None:
    for page in ("public/views/partials/head.php", "public/views/partials/scripts.php"):
        assert "leaflet" not in read(page).lower(), page
    dashboard = read("public/views/dashboard.php")
    assert "function loadLeaflet()" in dashboard
    assert "Leaflet load timed out" in dashboard


def test_only_a_failed_leaflet_load_shows_the_offline_hint() -> None:
    dashboard = read("public/views/dashboard.php")
    hook = dashboard[dashboard.index("loadLeaflet().then("):]
    hook = hook[:hook.index("});") + 3]
    assert ".catch(" not in hook  # init errors must not be reported as offline
    assert "mapEl.textContent = '';" in hook  # stale hint cleared on a later success
    assert "console.warn" in hook
