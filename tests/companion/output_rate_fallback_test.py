"""Tests for the output stream sample-rate fallback.

WASAPI (and some Windows host APIs) reject PortAudio streams opened at a
non-native sample rate with ``PaErrorCode -9997`` (invalid sample rate).
The companion streams IAX2 audio at 8000 Hz (ulaw), so an output device whose
native rate is 44100/48000 would fail to open and RX playback would be dead
while TX and the visualizer kept working.

When the device rejects RATE, the engine must reopen it at the device's native
rate and resample each 8000 Hz frame in the output callback. Run with:

    python -m pytest tests/companion/output_rate_fallback_test.py -v
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import companion.audio as audio
from companion.audio import AudioEngine, RATE, lin2ulaw


class _RateRejectingSoundDevice:
    """sounddevice stand-in whose output rejects 8000 Hz like WASAPI does."""

    def __init__(self, native_rate: float = 48000.0) -> None:
        self.native_rate = native_rate
        self.default = SimpleNamespace(device=(0, 1))
        self.output_attempts: list[int] = []

    def query_devices(self, index: int | None = None):
        devices = [
            {
                "name": "System Capture",
                "hostapi": 0,
                "default_samplerate": 48000.0,
                "max_input_channels": 2,
                "max_output_channels": 0,
            },
            {
                "name": "Generic Speakers",
                "hostapi": 0,
                "default_samplerate": self.native_rate,
                "max_input_channels": 0,
                "max_output_channels": 2,
            },
        ]
        return devices[index] if index is not None else devices

    def query_hostapis(self) -> list[dict]:
        return [{"name": "Windows WASAPI"}]

    def rec(self, frames: int, samplerate: int, channels: int, dtype: str, device: int) -> np.ndarray:
        return np.full((frames, channels), 900, dtype=np.int16)

    def wait(self) -> None:
        return None

    def InputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        return _FakeStream()

    def OutputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        rate = kwargs.get("samplerate")
        self.output_attempts.append(rate)
        if rate != self.native_rate:
            raise RuntimeError(
                "Error opening OutputStream: Invalid sample rate [PaErrorCode -9997]"
            )
        return _FakeStream()


class _FakeStream:
    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def close(self) -> None:
        return None


def test_output_stream_falls_back_to_native_rate(monkeypatch) -> None:
    """A device that rejects 8000 Hz must reopen at its native rate."""
    fake = _RateRejectingSoundDevice(native_rate=48000.0)
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine()

    engine.start()

    try:
        assert fake.output_attempts == [RATE, 48000]
        assert engine._output_stream is not None, "output stream never opened"
        assert engine._output_rate == 48000
    finally:
        engine.stop()


def test_output_stream_keeps_rate_when_device_accepts_it(monkeypatch) -> None:
    """A device that accepts 8000 Hz must not be reopened at another rate."""
    fake = _RateRejectingSoundDevice(native_rate=8000.0)
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine()

    engine.start()

    try:
        assert fake.output_attempts == [RATE]
        assert engine._output_rate == RATE
    finally:
        engine.stop()


def test_output_callback_resamples_to_native_rate() -> None:
    """At a native rate the callback must fill the whole device buffer."""
    from companion.jitter_buffer import AudioFrame

    engine = AudioEngine()
    engine._output_rate = 48000
    engine._jitter_buffer.reset()
    ulaw = lin2ulaw(np.full(160, 5000, dtype=np.int16).tobytes())
    engine._jitter_buffer.push(AudioFrame(timestamp_ms=0, payload=ulaw, received_at=0.0, sequence=0))

    outdata = np.zeros((960, 2), dtype=np.int16)
    engine._output_callback(outdata, 960, SimpleNamespace(), audio.sd.CallbackFlags(0) if audio.sd else 0)

    assert np.count_nonzero(outdata) > 0, "resampled frame produced silence"
    assert outdata.shape == (960, 2)
    # Left and right carry the same mono frame.
    assert np.array_equal(outdata[:, 0], outdata[:, 1])


def test_output_callback_pads_short_frames_with_silence() -> None:
    """A short frame must not leave stale samples in the device buffer."""
    engine = AudioEngine()
    engine._output_rate = 8000
    engine._jitter_buffer.reset()

    outdata = np.full((160, 2), 1234, dtype=np.int16)
    engine._output_callback(outdata, 160, SimpleNamespace(), 0)

    assert not np.any(outdata), "empty jitter buffer must output digital silence"


class _MultiApiSoundDevice:
    """Two host-API variants share a name; only one may accept 8000 Hz.

    Mirrors Windows: the same headset is listed by WASAPI (native 48000, and
    it rejects 8000) and by MME (accepts 8000). Pinning it by name must open
    the MME variant natively, not resample the WASAPI one.
    """

    def __init__(self, accept_8000_on: set[int]) -> None:
        self.accept_8000_on = accept_8000_on
        self.default = SimpleNamespace(device=(0, 1))
        self.attempts: list[tuple[int, int]] = []

    def query_devices(self, index: int | None = None):
        devices = [
            {
                "name": "System Capture",
                "hostapi": 0,
                "default_samplerate": 48000.0,
                "max_input_channels": 2,
                "max_output_channels": 0,
            },
            {  # WASAPI variant: native 48000
                "name": "Headset",
                "hostapi": 1,
                "default_samplerate": 48000.0,
                "max_input_channels": 0,
                "max_output_channels": 2,
            },
            {  # MME variant: native 44100
                "name": "Headset",
                "hostapi": 0,
                "default_samplerate": 44100.0,
                "max_input_channels": 0,
                "max_output_channels": 2,
            },
        ]
        return devices[index] if index is not None else devices

    def query_hostapis(self) -> list[dict]:
        return [{"name": "MME"}, {"name": "Windows WASAPI"}]

    def rec(self, frames: int, samplerate: int, channels: int, dtype: str, device: int) -> np.ndarray:
        return np.full((frames, channels), 900, dtype=np.int16)

    def wait(self) -> None:
        return None

    def InputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        return _FakeStream()

    def OutputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        device = kwargs.get("device")
        rate = kwargs.get("samplerate")
        self.attempts.append((device, rate))
        if rate == RATE and device not in self.accept_8000_on:
            raise RuntimeError(
                "Error opening OutputStream: Invalid sample rate [PaErrorCode -9997]"
            )
        return _FakeStream()


def test_pinned_device_prefers_native_8000_variant(monkeypatch) -> None:
    """Pinning a headset by name must open an 8000-native variant, not resample."""
    fake = _MultiApiSoundDevice(accept_8000_on={2})  # only the MME variant
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine(output_device="Headset")

    engine.start()

    try:
        # WASAPI (device 1) is tried at 8000 and rejected; MME (device 2)
        # accepts it. No native-rate (44100/48000) attempt means no resampling.
        assert (1, RATE) in fake.attempts
        assert (2, RATE) in fake.attempts
        assert all(rate == RATE for _, rate in fake.attempts)
        assert engine._output_rate == RATE
        assert engine._output_stream is not None
    finally:
        engine.stop()


def test_pinned_device_resamples_only_when_no_variant_accepts_8000(monkeypatch) -> None:
    """When no same-named variant opens at 8000 Hz, fall back to native + resample."""
    fake = _MultiApiSoundDevice(accept_8000_on=set())  # none accept 8000
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine(output_device="Headset")

    engine.start()

    try:
        # Both variants rejected 8000, so the chosen device reopens at 48000.
        assert (1, RATE) in fake.attempts
        assert (2, RATE) in fake.attempts
        assert fake.attempts[-1] == (1, 48000)
        assert engine._output_rate == 48000
        assert engine._output_stream is not None
    finally:
        engine.stop()


def test_auto_default_prefers_native_8000_variant(monkeypatch) -> None:
    """With no pinned device, the OS default must still avoid resampling.

    The OS default can itself be a host-API variant that rejects 8000 Hz (for
    example WASAPI). Detection stays automatic: the resolved default's own name
    is used to try its same-named siblings at 8000 Hz before resampling, so a
    fresh install left on "Automático" also gets clean G.711 audio.
    """
    fake = _MultiApiSoundDevice(accept_8000_on={2})  # default (1) rejects; MME sibling (2) accepts
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine()  # empty output_device -> OS default output (device 1)

    engine.start()

    try:
        # Default WASAPI (device 1) is tried at 8000 and rejected; the MME
        # sibling (device 2) accepts it. No native-rate attempt means no
        # resampling even though nothing was pinned.
        assert (1, RATE) in fake.attempts
        assert (2, RATE) in fake.attempts
        assert all(rate == RATE for _, rate in fake.attempts)
        assert engine._output_rate == RATE
        assert engine._output_stream is not None
    finally:
        engine.stop()
