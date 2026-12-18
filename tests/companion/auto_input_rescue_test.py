"""Signal-driven automatic microphone recovery.

When no microphone is pinned ("Automático"), the companion must try the OS
default first and, if that device stays silent while the operator is keyed,
rotate to another input and lock the first one that produces real signal.
The decision is per call and never uses a hardcoded device name or ``sd.rec``.

Run with:

    python -m pytest tests/companion/auto_input_rescue_test.py -v
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import companion.audio as audio
from companion.audio import AudioEngine, RATE


class _FakeStream:
    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeSoundDevice:
    """Minimal PortAudio stand-in that records every input open attempt."""

    def __init__(
        self,
        devices: list[dict],
        default: tuple[int, int] = (0, 2),
        reject_8000_on: tuple[int, ...] = (),
        invalid_devices: tuple[int, ...] = (),
    ) -> None:
        self.devices = devices
        self.default = SimpleNamespace(device=default)
        self.reject_8000_on = reject_8000_on
        self.invalid_devices = invalid_devices
        self.input_attempts: list[tuple[int, int]] = []
        self.probed: list[int] = []

    def query_devices(self, index: int | None = None):
        return self.devices[index] if index is not None else self.devices

    def query_hostapis(self) -> list[dict]:
        return [{"name": "Generic Audio"}, {"name": "Other Audio"}]

    def InputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        device = int(kwargs["device"])
        rate = int(kwargs["samplerate"])
        self.input_attempts.append((device, rate))
        if device in self.invalid_devices:
            raise RuntimeError(
                "Error opening InputStream: Invalid device [PaErrorCode -9996]"
            )
        if rate == RATE and device in self.reject_8000_on:
            raise RuntimeError(
                "Error opening InputStream: Invalid sample rate [PaErrorCode -9997]"
            )
        return _FakeStream()

    def OutputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        return _FakeStream()

    def rec(self, frames: int, samplerate: int, channels: int, dtype: str, device: int):
        self.probed.append(device)
        raise AssertionError("sd.rec input probe must never be used")

    def wait(self) -> None:
        return None


def _device(name: str, hostapi: int = 0, rate: float = 44100.0) -> dict:
    return {
        "name": name,
        "hostapi": hostapi,
        "default_samplerate": rate,
        "max_input_channels": 1,
        "max_output_channels": 0,
    }


def _speaker() -> dict:
    return {
        "name": "Generic Speakers",
        "hostapi": 0,
        "default_samplerate": 44100.0,
        "max_input_channels": 0,
        "max_output_channels": 2,
    }


def _loud_levels(engine: AudioEngine) -> None:
    """Feed frames that are unambiguously speech, no matter the mic scaling.

    Uses the actual input callback so auto-locking logic is exercised.
    """
    import numpy as np
    from companion.audio import AUTO_SIGNAL_FRAMES
    # 160 samples of ~10000 amplitude = clear speech well above threshold
    pcm = np.full((160, 1), 10000, dtype=np.int16)
    for _ in range(AUTO_SIGNAL_FRAMES):
        engine._input_callback(pcm, 160, None, None)


def test_input_opens_same_name_variant_when_8000_rejected(monkeypatch) -> None:
    """A mic variant that rejects 8 kHz must fall back to a same-name variant."""
    fake = _FakeSoundDevice(
        [_device("Generic Mic"), _device("Generic Mic", hostapi=1), _speaker()],
        reject_8000_on=(0,),
    )
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine(input_device="Generic Mic")

    engine.start()

    try:
        assert engine._input_stream is not None, "no input variant was opened"
        assert fake.input_attempts[0] == (0, RATE)
        assert fake.input_attempts[-1] == (1, RATE)
        assert fake.probed == []
    finally:
        engine.stop()


def test_invalid_input_device_variant_falls_back_to_working_one(monkeypatch) -> None:
    """An invalid first variant must not leave the chosen mic unopened."""
    fake = _FakeSoundDevice(
        [_device("Generic Mic"), _device("Generic Mic", hostapi=1), _speaker()],
        invalid_devices=(0,),
    )
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine(input_device="Generic Mic")

    engine.start()

    try:
        assert engine._input_stream is not None
        assert fake.input_attempts[-1] == (1, RATE)
    finally:
        engine.stop()


def test_auto_input_rotates_on_keyed_silence_and_locks_on_speech(monkeypatch) -> None:
    """Automatic mode finds a live mic from real callback signal, not a probe."""
    fake = _FakeSoundDevice([_device("Dead Default"), _device("Live Mic"), _speaker()])
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine()
    engine.is_ptt_active = lambda: True  # type: ignore[method-assign]
    engine.on_tx_audio = lambda payload: None  # type: ignore[assignment]
    engine.on_levels = lambda rms, spectrum, direction="tx": None  # type: ignore[assignment]

    engine.start()
    try:
        assert engine._input_device_id == 0
        assert fake.input_attempts == [(0, RATE)]

        # Operator is keyed but the default mic delivers silence for a full
        # window. The health tick must rotate, without probing any device.
        engine._auto_keyed_since = time.monotonic() - 10.0
        assert engine.check_health() is True
        assert fake.input_attempts[-1] == (1, RATE)
        assert engine._input_device_id == 1

        # Once the new mic carries speech the choice is pinned for the call.
        _loud_levels(engine)
        assert engine._auto_locked is True
        assert engine._auto_pinned_id == 1

        engine._auto_keyed_since = time.monotonic() - 10.0
        engine._last_restart = 0.0
        engine._input_silent_since = time.monotonic() - 30.0
        assert engine.check_health() is False
        assert fake.input_attempts == [(0, RATE), (1, RATE)]
        assert fake.probed == []
    finally:
        engine.stop()


def test_explicit_input_is_never_rotated(monkeypatch) -> None:
    """A pinned microphone is used exactly, even when it stays silent."""
    fake = _FakeSoundDevice([_device("Dead Default"), _device("Live Mic"), _speaker()])
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine(input_device="Dead Default")
    engine.is_ptt_active = lambda: True  # type: ignore[method-assign]
    engine.on_levels = lambda rms, spectrum, direction="tx": None  # type: ignore[assignment]

    engine.start()
    try:
        engine._auto_keyed_since = time.monotonic() - 10.0
        engine._last_restart = time.monotonic()
        assert engine.check_health() is False
        assert fake.input_attempts == [(0, RATE)]
        assert engine._auto_locked is False
    finally:
        engine.stop()
