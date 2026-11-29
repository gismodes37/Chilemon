"""Tests for dynamic audio device re-resolution.

The companion must follow the OS default device (or the configured name) while
it runs, instead of holding onto the device that happened to be default at
startup. Run with:

    python -m pytest tests/companion/audio_device_test.py -v
"""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import numpy as np

import companion.audio as audio
from companion.audio import AudioEngine, SILENT_INPUT_S


def _engine() -> AudioEngine:
    engine = AudioEngine()
    engine._running = True
    engine._input_stream = object()  # type: ignore[assignment]
    engine._output_stream = object()  # type: ignore[assignment]
    engine._input_device_id = 0
    engine._output_device_id = 0
    engine._default_device_ids = (0, 0)
    engine._current_device_ids = lambda: (0, 0)  # type: ignore[method-assign]
    now = time.monotonic()
    engine._last_input_callback = now
    engine._last_output_callback = now
    return engine


def _spy_restart(engine: AudioEngine) -> list[str]:
    calls: list[str] = []
    engine.stop = lambda: calls.append("stop")  # type: ignore[method-assign]
    engine.start = lambda: calls.append("start")  # type: ignore[method-assign]
    return calls


def test_changed_default_device_reopens_streams() -> None:
    """A new OS default input must be picked up without a manual restart."""
    engine = _engine()
    engine._current_device_ids = lambda: (1, 0)  # type: ignore[method-assign]
    calls = _spy_restart(engine)

    assert engine.check_health() is True
    assert calls == ["stop", "start"]


def test_silent_input_reopens_streams() -> None:
    """A keyed mic delivering silence still needs device recovery."""
    engine = _engine()
    engine.is_ptt_active = lambda: True  # type: ignore[method-assign]
    engine._input_silent_since = time.monotonic() - SILENT_INPUT_S - 1
    calls = _spy_restart(engine)

    assert engine.check_health() is True
    assert calls == ["stop", "start"]
    assert engine._input_silent_since == 0.0, "silence timer must reset on restart"


class _ProbeSoundDevice:
    """Minimal sounddevice stand-in with generic device names and known levels."""

    def __init__(self, levels: dict[int, int]) -> None:
        self.levels = levels
        self.default = SimpleNamespace(device=(0, 3))
        self.probed: list[int] = []

    def query_devices(self) -> list[dict]:
        common = {
            "hostapi": 0,
            "default_samplerate": 44100.0,
            "max_output_channels": 0,
        }
        return [
            {**common, "name": "System Capture", "max_input_channels": 2},
            {**common, "name": "Generic Headset", "max_input_channels": 1},
            {**common, "name": "Generic Camera", "max_input_channels": 1},
            {
                "name": "Generic Speakers",
                "hostapi": 0,
                "default_samplerate": 44100.0,
                "max_input_channels": 0,
                "max_output_channels": 2,
            },
        ]

    def query_hostapis(self) -> list[dict]:
        return [{"name": "Generic Audio"}]

    def rec(self, frames: int, samplerate: int, channels: int, dtype: str, device: int) -> np.ndarray:
        self.probed.append(device)
        return np.full((frames, channels), self.levels[device], dtype=np.int16)

    def wait(self) -> None:
        return None


def test_auto_input_selection_skips_dead_default(monkeypatch) -> None:
    """Auto-detection must pick a live mic, not follow a digital-zero default."""
    fake = _ProbeSoundDevice({0: 0, 1: 900, 2: 300})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine()._pick_input_device() == 1
    assert 0 in fake.probed and 1 in fake.probed


def test_auto_input_selection_keeps_live_default_over_noisy_camera(monkeypatch) -> None:
    """A quiet but live default must win over a louder room-noise microphone."""
    fake = _ProbeSoundDevice({0: 5, 1: 900, 2: 300})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine()._pick_input_device() == 0
    assert fake.probed == [0]


def test_auto_input_selection_keeps_default_when_all_mics_are_dead(monkeypatch) -> None:
    """A device that reads digital zero cannot be rescued by switching."""
    fake = _ProbeSoundDevice({0: 0, 1: 0, 2: 0})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine()._pick_input_device() == 0


def test_live_explicit_input_is_kept(monkeypatch) -> None:
    """A healthy explicit device stays selected; the probe only verifies it."""
    fake = _ProbeSoundDevice({0: 1, 1: 900, 2: 300})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine(input_device="Generic Camera")._pick_input_device() == 2
    assert fake.probed == [2]


def test_dead_explicit_input_falls_back_to_a_live_mic(monkeypatch) -> None:
    """A digital-zero explicit input must not leave TX and levels dead."""
    fake = _ProbeSoundDevice({0: 0, 1: 900, 2: 0})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine(input_device="Generic Camera")._pick_input_device() == 1
    assert 2 in fake.probed and 1 in fake.probed


def test_residual_noise_explicit_input_falls_back_to_a_live_mic(monkeypatch) -> None:
    """A mic reading a fraction of an LSB is dead, not a live selection.

    The Windows MME input for "Micrófono (High Definition Audio)" opens and
    reads 0.5 LSB of residual noise while real mics read 9+ LSB. Treating that
    noise as live keeps TX silent while the call state still says active.
    """
    fake = _ProbeSoundDevice({0: 1, 1: 10, 2: 0})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine(input_device="System Capture")._pick_input_device() == 1
    assert 0 in fake.probed and 1 in fake.probed


def test_explicit_os_default_still_probes_for_a_live_mic(monkeypatch) -> None:
    """Selecting the dead OS default by name must not disable the live probe."""
    fake = _ProbeSoundDevice({0: 0, 1: 900, 2: 300})
    monkeypatch.setattr(audio, "sd", fake)

    assert AudioEngine(input_device="System Capture")._pick_input_device() == 1
    assert 0 in fake.probed and 1 in fake.probed


class _RecordingStream:
    """Stream that records whether PortAudio teardown was active on open."""

    def __init__(self, kind: str, sd: "_BlockingRefreshSoundDevice") -> None:
        self.kind = kind
        self.sd = sd

    def start(self) -> None:
        self.sd.stream_events.append((self.kind, self.sd.crit))

    def stop(self) -> None:
        return None

    def close(self) -> None:
        return None


class _BlockingRefreshSoundDevice(_ProbeSoundDevice):
    """PortAudio stand-in that holds teardown open until the test releases it."""

    def __init__(self) -> None:
        super().__init__({0: 0, 1: 0, 2: 0})
        self.enter_evt = threading.Event()
        self.release_evt = threading.Event()
        self.crit = 0
        self.stream_events: list[tuple[str, int]] = []

    def query_devices(self, index: int | None = None):
        devices = super().query_devices()
        return devices[index] if index is not None else devices

    def _terminate(self) -> None:
        self.crit += 1
        self.enter_evt.set()
        self.release_evt.wait(2)
        self.crit -= 1

    def _initialize(self) -> None:
        return None

    def InputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        return _RecordingStream("in", self)

    def OutputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        return _RecordingStream("out", self)


def test_portaudio_refresh_never_overlaps_stream_open(monkeypatch) -> None:
    """An idle device refresh and a new call must not tear down PortAudio twice."""
    fake = _BlockingRefreshSoundDevice()
    monkeypatch.setattr(audio, "sd", fake)
    engine = AudioEngine()
    errors: list[Exception] = []

    def refresh() -> None:
        try:
            engine.available_devices()
        except Exception as exc:
            errors.append(exc)

    def open_streams() -> None:
        try:
            engine.start()
        except Exception as exc:
            errors.append(exc)

    refresh_thread = threading.Thread(target=refresh)
    start_thread = threading.Thread(target=open_streams)
    refresh_thread.start()
    assert fake.enter_evt.wait(2), "idle refresh did not reach PortAudio teardown"
    start_thread.start()
    # Observe overlap BEFORE releasing teardown; is_alive() alone is timing-dependent.
    deadline = time.monotonic() + 0.3
    while time.monotonic() < deadline and not fake.stream_events:
        time.sleep(0.01)
    overlap = any(crit > 0 for _, crit in fake.stream_events)
    fake.release_evt.set()
    refresh_thread.join(2)
    start_thread.join(2)

    assert not errors
    assert not refresh_thread.is_alive() and not start_thread.is_alive()
    assert len(fake.stream_events) == 2
    assert not overlap, "stream opened during active teardown: %s" % fake.stream_events


def test_probed_device_is_not_a_default_change() -> None:
    """Choosing a live mic must not look like the OS default changed."""
    engine = _engine()
    engine._input_device_id = 1  # probed live mic
    engine._default_device_ids = (0, 0)
    calls = _spy_restart(engine)

    assert engine.check_health() is False
    assert calls == []


def test_active_input_does_not_reopen_streams() -> None:
    """Normal mic levels must not cause needless stream churn."""
    engine = _engine()
    calls = _spy_restart(engine)

    assert engine.check_health() is False
    assert calls == []


def test_restart_cooldown_prevents_a_loop() -> None:
    """Repeated silent checks must not restart on every health tick."""
    engine = _engine()
    engine.is_ptt_active = lambda: True  # type: ignore[method-assign]
    engine._input_silent_since = time.monotonic() - SILENT_INPUT_S - 1
    engine._last_restart = time.monotonic()
    calls = _spy_restart(engine)

    assert engine.check_health() is False
    assert calls == []


def test_emit_levels_tracks_silence_and_activity() -> None:
    """While keyed, the silence timer starts on quiet frames and resets on audio."""
    engine = _engine()
    engine.on_levels = lambda rms, spectrum: None  # type: ignore[assignment]
    engine.is_ptt_active = lambda: True  # type: ignore[method-assign]

    engine._emit_levels(b"\xff" * 160)  # ulaw 0xFF decodes to silence
    assert engine._input_silent_since > 0.0

    engine._emit_levels(b"\x00" * 160)  # ulaw 0x00 decodes to full scale
    assert engine._input_silent_since == 0.0

    engine._emit_levels(b"\xff" * 160)  # silence again while keyed
    assert engine._input_silent_since > 0.0
    engine.is_ptt_active = lambda: False  # type: ignore[method-assign]
    engine._emit_levels(b"\xff" * 160)  # listening again clears the timer
    assert engine._input_silent_since == 0.0
