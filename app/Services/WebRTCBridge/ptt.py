"""
Who is on the air, and when they must be taken off it.

The bridge keys the node with a DTMF toggle, so a lost "unkey" leaves the
transmitter on. This module decides; ``server.py`` sends the tones. Rules:

- one operator at a time: a second key would toggle the first one off;
- only that operator's audio and release count, and losing them is a release;
- no audio for ``AUDIO_GAP`` seconds releases, and the audio coming back while
  the button is still held keys again;
- nobody stays on the air longer than ``max_seconds``: after that the button has
  to be released first.

Standard library only, and the clock is an argument, so the rules stay testable.
"""

from __future__ import annotations

from typing import Any, Optional

AUDIO_GAP = 2.0
DEFAULT_MAX_SECONDS = 180
MIN_MAX_SECONDS = 10

SEND = "send"
REKEY = "rekey"
DROP = "drop"


class PttGate:
    def __init__(self, max_seconds: int = DEFAULT_MAX_SECONDS) -> None:
        self.max_seconds = max(MIN_MAX_SECONDS, max_seconds)
        self.active = False
        self._holder: Optional[Any] = None
        self._timed_out = False
        self._started = 0.0
        self._last_audio = 0.0

    def key(self, peer: Any, now: float) -> bool:
        """True when the transmitter must be turned on for ``peer``."""
        if self.active:
            return False
        self.active = True
        self._holder = peer
        self._timed_out = False
        self._started = self._last_audio = now
        return True

    def release(self, peer: Any) -> bool:
        """``peer`` let go or is gone. True when the transmitter must be turned off."""
        if peer is not self._holder:
            return False
        was_active = self.active
        self.reset()
        return was_active

    def audio(self, peer: Any, now: float) -> str:
        """What to do with a frame from ``peer``: SEND, REKEY (then send) or DROP."""
        if peer is not self._holder or self._timed_out:
            return DROP
        self._last_audio = now
        if self.active:
            return SEND
        self.active = True
        return REKEY

    def expired(self, now: float) -> Optional[str]:
        """Reason to turn the transmitter off now, or None. It counts as done."""
        if not self.active:
            return None
        if now - self._started >= self.max_seconds:
            self.active = False
            self._timed_out = True
            return f"time limit ({self.max_seconds}s)"
        if now - self._last_audio >= AUDIO_GAP:
            self.active = False
            return f"no audio for {AUDIO_GAP:.0f}s"
        return None

    def reset(self) -> None:
        """The call is gone: there is nothing left to key."""
        self.active = False
        self._holder = None
        self._timed_out = False
