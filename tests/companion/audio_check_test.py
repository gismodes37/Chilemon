"""Tests for the installer's audio self-check.

A clean install must prove RX playback before it reports success. The check
reuses the real AudioEngine, so it covers the native-rate fallback too: a
device that rejects 8000 Hz still passes once it opens at its native rate.

Run with: python -m pytest tests/companion/audio_check_test.py -v
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import companion.audio as audio
from companion.audio_check import check_audio


class _Stream:
    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeSoundDevice:
    """sounddevice stand-in with a selectable set of accepted output rates."""

    def __init__(self, accepted_output_rates, input_ok: bool = True) -> None:
        self.accepted = set(accepted_output_rates)
        self.input_ok = input_ok
        self.default = SimpleNamespace(device=(0, 1))

    def query_devices(self, index: int | None = None):
        devices = [
            {
                "name": "System Capture",
                "hostapi": 0,
                "default_samplerate": 48000.0,
                "max_input_channels": 1,
                "max_output_channels": 0,
            },
            {
                "name": "Generic Speakers",
                "hostapi": 0,
                "default_samplerate": 48000.0,
                "max_input_channels": 0,
                "max_output_channels": 2,
            },
        ]
        return devices[index] if index is not None else devices

    def query_hostapis(self) -> list[dict]:
        return [{"name": "Fake Audio"}]

    def rec(self, frames: int, samplerate: int, channels: int, dtype: str, device: int) -> np.ndarray:
        return np.full((frames, channels), 900, dtype=np.int16)

    def wait(self) -> None:
        return None

    def InputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        if not self.input_ok:
            raise RuntimeError("no microphone")
        return _Stream()

    def OutputStream(self, **kwargs):  # type: ignore[no-untyped-def]
        if kwargs.get("samplerate") not in self.accepted:
            raise RuntimeError(
                "Error opening OutputStream: Invalid sample rate [PaErrorCode -9997]"
            )
        return _Stream()


def test_check_passes_when_device_only_accepts_native_rate(monkeypatch) -> None:
    """A WASAPI output that rejects 8000 Hz still proves RX via the fallback."""
    monkeypatch.setattr(audio, "sd", _FakeSoundDevice({48000}))
    assert check_audio() == 0


def test_check_fails_when_no_output_stream_opens(monkeypatch) -> None:
    """No speaker stream must fail the install instead of reporting success."""
    monkeypatch.setattr(audio, "sd", _FakeSoundDevice(set()))
    assert check_audio() == 1


def test_check_passes_without_input_but_warns(monkeypatch) -> None:
    """A missing microphone keeps the install usable: only TX is affected."""
    monkeypatch.setattr(audio, "sd", _FakeSoundDevice({8000, 48000}, input_ok=False))
    assert check_audio() == 0
