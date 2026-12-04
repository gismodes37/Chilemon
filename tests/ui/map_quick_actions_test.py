"""Static contract for the community-map quick actions.

The dashboard has no runnable PHP in this environment, so the quick-access
buttons are pinned here. A fresh install must expose both actions even when
config/local.php does not define hub_url.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = (ROOT / "public" / "views" / "dashboard.php").read_text(
    encoding="utf-8", errors="replace"
)
INSTALLER = (ROOT / "install" / "install_chilemon.sh").read_text(
    encoding="utf-8", errors="replace"
)
APP_CONFIG = (ROOT / "config" / "app.php").read_text(
    encoding="utf-8", errors="replace"
)

QUICK_ACTIONS_START = '<div class="d-flex flex-wrap justify-content-center gap-2">'
QUICK_ACTIONS_END = "</div>\n            </div>\n        </div>\n    </div>"
PUBLIC_HUB_URL = "https://chilemon-map.lab-stg.com"
SHARED_BUTTON_CLASSES = "btn btn-outline-success btn-sm py-1 px-3"


def _quick_actions() -> str:
    section = DASHBOARD.split('<h5 class="mb-3"><i class="bi bi-grid-3x3-gap"></i> Accesos rápidos</h5>', 1)[1]
    return section.split(QUICK_ACTIONS_END, 1)[0]


def test_registration_action_opens_modal_with_standard_size() -> None:
    actions = _quick_actions()
    assert 'data-bs-target="#regModal"' in actions, "registration modal action missing from quick access"
    assert "Registrar en el mapa" in actions
    assert f'class="{SHARED_BUTTON_CLASSES}"' in actions


def test_map_action_still_opens_new_tab_with_standard_size() -> None:
    actions = _quick_actions()
    assert "ChileMon Map" in actions
    assert "window.open(" in actions
    assert "'_blank'" in actions


def test_both_quick_actions_share_exact_button_classes() -> None:
    actions = _quick_actions()
    expected = 'class="btn btn-outline-success btn-sm py-1 px-3"'
    for label in ("ChileMon Map", "Registrar en el mapa"):
        button = actions.split(label, 1)[0].rsplit("<button", 1)[1]
        assert expected in button, label + " does not use the shared button size"


def test_fresh_install_defaults_to_the_public_hub() -> None:
    assert "DEFAULT_HUB_URL" in APP_CONFIG
    assert PUBLIC_HUB_URL in APP_CONFIG
    assert '?: DEFAULT_HUB_URL' in APP_CONFIG.replace("\n", "").replace("  ", " ") or (
        "DEFAULT_HUB_URL" in APP_CONFIG.split("if (!defined('HUB_URL'))", 1)[1]
    )
    assert PUBLIC_HUB_URL in INSTALLER
    # Fresh install: the hub prompt is pre-filled with the public default, so
    # pressing Enter keeps the public hub.
    assert 'read_with_default "URL del hub del mapa comunitario: " "$DEFAULT_HUB_URL"' in INSTALLER


def test_fresh_install_does_not_ask_for_a_token() -> None:
    assert "Token de registro del hub (opcional)" not in INSTALLER
    assert "'registration_token' => '${safe_registration_token}'" in INSTALLER


def test_modal_reuses_issued_token_and_links_to_the_map() -> None:
    assert 'name="registration_token" id="regTokenInput"' in DASHBOARD
    assert "chilemon_reg_token_" in DASHBOARD
    assert "result.data.registration_token" in DASHBOARD
    assert "Ver en el mapa" in DASHBOARD
    assert "link.target = '_blank'" in DASHBOARD
