"""
The PTT/TX chain must be diagnosable from companion.log in one test.

The 2026-12-18 incident: the user tried every input device and none
produced TX while RX worked. The log could not localize the failure
because no hop of the chain logged at INFO: ptt_key refused silently,
send_audio returned False silently, and IAX2Session.send_voice returns
False without a log line. The auto-lock line proved the front of the
chain (widget ptt key -> ptt_active=True -> mic capturing), so the
missing observability was downstream of the gate.

Run with: python -m pytest tests/companion/ptt_tx_observability_test.py -v
"""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock

from companion.session import CompanionSession


def _session(
    ptt: bool, in_call: bool = True, voice_ok: bool = True
) -> tuple[CompanionSession, MagicMock]:
    session = CompanionSession.__new__(CompanionSession)
    iax = MagicMock()
    iax.send_voice.return_value = voice_ok
    iax.send_dtmf.return_value = True
    iax.in_call = True
    session._session = iax
    session._in_call = in_call
    session.ptt_active = ptt
    session._emit_status = AsyncMock()
    return session, iax


def test_ptt_key_logs_dtmf_result(caplog) -> None:
    """A successful key must be visible in the log with the DTMF result."""
    session, iax = _session(ptt=False)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        asyncio.run(session.ptt_key())

    assert "PTT keyed" in caplog.text
    assert "sent=True" in caplog.text
    iax.send_dtmf.assert_called_once_with("*")
    assert session.ptt_active is True


def test_ptt_key_refusal_is_logged_as_warning(caplog) -> None:
    """A refused key must say why, instead of returning silently."""
    session, iax = _session(ptt=False, in_call=False)

    with caplog.at_level(logging.WARNING, logger="companion.session"):
        asyncio.run(session.ptt_key())

    assert "PTT key ignored" in caplog.text
    iax.send_dtmf.assert_not_called()
    assert session.ptt_active is False


def test_first_tx_frame_logs_flow_once(caplog) -> None:
    """The first accepted frame after a key proves audio reached IAX2."""
    session, _ = _session(ptt=True)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        session.send_audio(bytes(160))
        session.send_audio(bytes(160))

    assert caplog.text.count("TX voice flowing") == 1


def test_unkey_logs_frame_summary(caplog) -> None:
    """Unkey must report how many frames actually left during the key."""
    session, _ = _session(ptt=True)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        for _ in range(3):
            session.send_audio(bytes(160))
        asyncio.run(session.ptt_unkey())

    assert "PTT unkeyed" in caplog.text
    assert "3 frames sent" in caplog.text
    assert session.ptt_active is False


def test_not_keyed_frames_stay_silent(caplog) -> None:
    """Listening is expected silence: unkeyed frames must not log."""
    session, _ = _session(ptt=False)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        session.send_audio(bytes(160))

    assert "TX voice" not in caplog.text
    assert "PTT" not in caplog.text


def test_refused_voice_logs_once_and_counts(caplog) -> None:
    """IAX2 refusing frames while keyed must be loud, but not spammy."""
    session, _ = _session(ptt=True, voice_ok=False)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        for _ in range(5):
            session.send_audio(bytes(160))
        asyncio.run(session.ptt_unkey())

    assert caplog.text.count("TX voice refused") == 1
    assert "0 frames sent" in caplog.text
    assert "5 refused" in caplog.text


def test_remote_disconnect_logs_summary_while_keyed(caplog) -> None:
    """A dropped call with PTT held must still report the frame counts."""
    session, _ = _session(ptt=True)

    with caplog.at_level(logging.INFO, logger="companion.session"):
        session.send_audio(bytes(160))
        asyncio.run(session._on_disconnect())

    assert "PTT dropped by remote disconnect" in caplog.text
    assert "1 frames sent" in caplog.text
    assert session.ptt_active is False
