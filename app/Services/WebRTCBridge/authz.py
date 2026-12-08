"""
WebSocket token identity for the bridge.

``ptt-ws-token.php`` mints ``<username>:<16 hex>``, signed with ``WEBRTC_SECRET``.
Two shapes exist, and which one verifies tells the bridge the user's role:

    regular: HMAC(<username>)          (the browser PTT token)
    admin:   HMAC("admin|<username>")  (node links, mirroring connect.php)

Only the admin shape may change radio links: the dashboard guards
``connect.php``/``disconnect.php`` with ``Auth::requireAdmin()`` and the phone must
not be a softer door. Signing the role instead of trusting a parameter means a
token cannot be escalated without the shared secret.

Standard library only, so the rules stay testable where aiohttp/aiortc/audioop
are unavailable.
"""

from __future__ import annotations

import hmac
from hashlib import sha256
from typing import Optional, Tuple

ADMIN_PREFIX = "admin|"
_SIGNATURE_HEX = 16


def _sign(secret: str, message: str) -> str:
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), sha256).hexdigest()[
        :_SIGNATURE_HEX
    ]


def token_identity(secret: str, token: str) -> Optional[Tuple[str, bool]]:
    """Return ``(username, is_admin)`` for a valid token, else ``None``.

    The username is everything before the first colon; the separator is the
    first colon so a name can never smuggle a signature separator.
    """
    if not secret or not token:
        return None

    username, sep, signature = token.partition(":")
    if not sep or not username or not signature:
        return None

    # Admin first: `admin|user` is a different message, so only one can match.
    if hmac.compare_digest(signature, _sign(secret, ADMIN_PREFIX + username)):
        return username, True
    if hmac.compare_digest(signature, _sign(secret, username)):
        return username, False
    return None
