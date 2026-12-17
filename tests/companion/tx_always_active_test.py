"""
Tests for the always-active TX path in the companion.

The mic stream delivers frames for the whole call. The PTT transmit gate
lives in CompanionSession.send_audio; there is no idle "rest" state and no
pre-roll, so a quiet operator can never be silently switched off.

Run with: python -m pytest tests/companion/tx_always_active_test.py -v
"""

from __future__ import annotations

from companion.audio import AudioEngine


def _engine() -> tuple[AudioEngine, list[bytes]]:
    engine = AudioEngine()
    engine._running = True
    sent: list[bytes] = []
    engine.on_tx_audio = sent.append
    return engine, sent


def test_silence_never_stops_mic_frames() -> None:
    """A long quiet period must not stop the mic or enter a rest state."""
    engine, sent = _engine()

    for i in range(5):
        engine._handle_tx(bytes([i]))

    assert sent == [bytes([i]) for i in range(5)]


def test_no_rest_state_is_exposed() -> None:
    """The dashboard must not receive a rest state from the companion."""
    engine, _ = _engine()
    assert "tx_state" not in engine.get_audio_stats()
