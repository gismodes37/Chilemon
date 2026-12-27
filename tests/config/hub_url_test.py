"""HUB_URL must resolve to the current public hub domain.

The installer used to write the legacy hub domain into config/local.php, which
is not versioned, so config/app.php translates legacy values at load time.
These guards pin the current default, the legacy translation, and the
passthrough of a custom hub URL, so a future domain change cannot silently
leave old installs pointing at a dead domain.

Run with: python -m pytest tests/config/hub_url_test.py -v
"""

import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]

CURRENT_HUB_URL = "https://hub.chilemon.app"
LEGACY_HUB_URLS = ("https://www.chilemon.app", "https://chilemon.app")

CONFIG = (ROOT / "config" / "app.php").read_text(encoding="utf-8")
INSTALLER = (ROOT / "install" / "install_chilemon.sh").read_text(
    encoding="utf-8", errors="replace"
)


def _resolve_hub_url(configured: str | None) -> str:
    """Load config/app.php in a clean PHP process and return HUB_URL.

    The env var wins over config/local.php, so the result is deterministic on
    every machine regardless of the developer's local configuration.
    """
    env = dict(os.environ, CHILEMON_ENV="dev", CHILEMON_NODE="1")
    if configured is not None:
        env["CHILEMON_HUB_URL"] = configured
    else:
        env.pop("CHILEMON_HUB_URL", None)
    result = subprocess.run(
        ["php", "-r", "require 'config/app.php'; echo HUB_URL;"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_default_and_installer_use_the_current_hub_domain() -> None:
    match = re.search(r"define\('DEFAULT_HUB_URL',\s*'([^']+)'\)", CONFIG)
    assert match, "DEFAULT_HUB_URL must be a literal in config/app.php"
    assert match.group(1) == CURRENT_HUB_URL
    assert f'DEFAULT_HUB_URL="{CURRENT_HUB_URL}"' in INSTALLER


def test_legacy_hub_domains_are_translated() -> None:
    assert "$legacyHubUrls" in CONFIG
    for legacy in LEGACY_HUB_URLS:
        assert f"'{legacy}'" in CONFIG, f"legacy domain {legacy} missing from translation list"
    assert "configuredHubUrl = DEFAULT_HUB_URL" in CONFIG


@pytest.mark.skipif(shutil.which("php") is None, reason="php CLI not available")
def test_legacy_value_resolves_to_current_hub_domain() -> None:
    for legacy in LEGACY_HUB_URLS:
        assert _resolve_hub_url(legacy) == CURRENT_HUB_URL, legacy
        assert _resolve_hub_url(legacy + "/") == CURRENT_HUB_URL, legacy + "/"


@pytest.mark.skipif(shutil.which("php") is None, reason="php CLI not available")
def test_custom_hub_url_passes_through_unchanged() -> None:
    custom = "https://hub.example.test"
    assert _resolve_hub_url(custom) == custom
