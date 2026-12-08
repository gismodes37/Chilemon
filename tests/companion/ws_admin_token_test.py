"""Admin capability for node links (spec S11).

The dashboard requires the **admin** role to connect or disconnect a node
(``public/api/connect.php`` → ``Auth::requireAdmin()``): changing the radio links
affects the whole network. The phone arrives through ``/ws``, where the only
credential is the HMAC token minted by ``ptt-ws-token.php`` — which by design is
available to **any** logged-in user because the browser PTT uses it too.

Linking therefore needs a capability the token itself carries: an admin token
signs ``admin|<username>``, a regular one signs the bare username. The bridge
learns the role from which signature verifies, so nothing can be forged without
the shared secret, and the browser PTT keeps working with an opaque token.

Run with: python -m pytest tests/companion/ws_admin_token_test.py -v
"""

from __future__ import annotations

import hmac
from hashlib import sha256

from app.Services.WebRTCBridge.authz import token_identity

SECRET = "test-secret"


def _sign(message: str) -> str:
    return hmac.new(SECRET.encode(), message.encode(), sha256).hexdigest()[:16]


def _token(username: str, admin: bool) -> str:
    message = f"admin|{username}" if admin else username
    return f"{username}:{_sign(message)}"


def test_regular_user_token_is_not_admin() -> None:
    assert token_identity(SECRET, _token("pepe", admin=False)) == ("pepe", False)


def test_admin_token_is_recognized() -> None:
    assert token_identity(SECRET, _token("pepe", admin=True)) == ("pepe", True)


def test_admin_signature_does_not_grant_admin_to_another_user() -> None:
    stolen = _token("pepe", admin=True).split(":", 1)[1]
    assert token_identity(SECRET, f"otro:{stolen}") is None


def test_bad_signature_is_rejected() -> None:
    assert token_identity(SECRET, "pepe:0000000000000000") is None


def test_malformed_token_is_rejected() -> None:
    assert token_identity(SECRET, "no-colon") is None


def test_missing_secret_never_validates() -> None:
    assert token_identity("", _token("pepe", admin=True)) is None


def test_cannot_escalate_by_appending_an_admin_prefix() -> None:
    """The username owns the message; a crafted name must not look like a role."""
    assert token_identity(SECRET, f"admin|pepe:{_sign('pepe')}") is None
