"""
Contract for the dashboard-controlled audio device selector.

The companion enumerates its own PC devices, accepts explicit names and maps
"Automático" to an empty override. No device name or index is hardcoded.
Run with: python -m pytest tests/companion/audio_device_selection_test.py -q
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from companion import audio as audio_mod
from companion import main as main_mod
from companion.ws_server import MSG_AUDIO_DEVICE_LIST, WSServer

ROOT = Path(__file__).resolve().parents[2]


class _FakeDevices:
    def __init__(self) -> None:
        self.default = SimpleNamespace(device=(0, 2))

    def query_devices(self) -> list[dict]:
        common = {"default_samplerate": 44100.0}
        return [
            {**common, "name": "Mic", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
            {**common, "name": "Mic", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0},
            {**common, "name": "Speaker", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2},
        ]

    def query_hostapis(self) -> list[dict]:
        return [{"name": "MME"}, {"name": "WASAPI"}]


class _CapturingWS:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_str(self, payload: str) -> None:
        self.sent.append(json.loads(payload))


def test_device_list_is_directed_to_the_requesting_peer() -> None:
    server = WSServer()

    async def request() -> dict:
        return {
            "inputs": [{"name": "Mic", "label": "WASAPI · Mic"}],
            "outputs": [{"name": "Speaker", "label": "MME · Speaker"}],
            "input": "",
            "output": "",
        }

    server.on_audio_devices_request = request
    ws = _CapturingWS()
    asyncio.run(server._handle_message(ws, '{"type":"audio_devices","action":"list"}'))

    assert len(ws.sent) == 1
    assert ws.sent[0]["type"] == MSG_AUDIO_DEVICE_LIST
    assert ws.sent[0]["inputs"][0]["name"] == "Mic"


def test_device_selection_sanitizes_names_and_auto() -> None:
    server = WSServer()
    calls: list[tuple[str, str]] = []

    async def select(input_name: str, output_name: str) -> None:
        calls.append((input_name, output_name))

    server.on_audio_device_select = select
    for message, want in [
        ('{"type":"audio_devices","action":"select","input":" Mic ","output":"Speaker"}', ("Mic", "Speaker")),
        ('{"type":"audio_devices","action":"select","input":"Automático","output":"AUTO"}', ("", "")),
        ('{"type":"audio_devices","action":"select","input":5,"output":null}', ("", "")),
    ]:
        asyncio.run(server._handle_message(None, message))
        assert calls[-1] == want


def test_audio_engine_enumerates_once_per_name_and_sets_explicit_devices(monkeypatch) -> None:
    monkeypatch.setattr(audio_mod, "sd", _FakeDevices())
    engine = audio_mod.AudioEngine()

    listed = engine.available_devices()
    assert [item["name"] for item in listed["inputs"]] == ["Mic"]
    assert [item["name"] for item in listed["outputs"]] == ["Speaker"]
    assert "WASAPI" in listed["inputs"][0]["label"]
    assert listed["input"] == "" and listed["output"] == ""

    assert engine.set_devices(" Mic ", "Speaker") is True
    assert engine.set_devices("Mic", "Speaker") is False
    assert engine._input_device == "Mic"
    assert engine._output_device == "Speaker"
    assert engine.available_devices()["input"] == "Mic"

    assert engine.set_devices("", "") is True
    assert engine._input_device == "" and engine._output_device == ""


class _FakeAudioEngine:
    def __init__(self, running: bool) -> None:
        self._running = running
        self.events: list[str] = []
        self.devices: tuple[str, str] | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def set_devices(self, input_device: str, output_device: str) -> bool:
        self.events.append(f"set:{input_device}:{output_device}")
        choice = (input_device, output_device)
        if choice == self.devices:
            return False
        self.devices = choice
        return True

    def stop(self) -> None:
        self.events.append("stop")
        self._running = False

    def start(self) -> None:
        self.events.append("start")
        self._running = True

    def available_devices(self) -> dict:
        return {"inputs": [], "outputs": [], "input": "Mic", "output": ""}


class _BroadcastWS:
    def __init__(self) -> None:
        self.broadcasts: list[dict] = []

    async def broadcast_audio_devices(self, devices: dict) -> None:
        self.broadcasts.append(devices)


def test_main_wires_device_selector_callbacks() -> None:
    main = (ROOT / "companion" / "main.py").read_text(encoding="utf-8")
    assert "self.ws_server.on_audio_devices_request = self._on_audio_devices_request" in main
    assert "self.ws_server.on_audio_device_select = self._on_audio_device_select" in main
    assert "def _apply_audio_devices(" in main


def test_device_selection_restarts_only_active_streams() -> None:
    for running, want in [
        (True, ["set:Mic:Speaker", "stop", "start"]),
        (False, ["set:Mic:Speaker"]),
    ]:
        app = object.__new__(main_mod.CompanionApp)
        app.audio = _FakeAudioEngine(running)
        app.ws_server = _BroadcastWS()

        asyncio.run(app._on_audio_device_select("Mic", "Speaker"))

        assert app.audio.events == want
        assert app.ws_server.broadcasts[0]["input"] == "Mic"


def test_unchanged_device_selection_does_not_restart_streams() -> None:
    app = object.__new__(main_mod.CompanionApp)
    app.audio = _FakeAudioEngine(True)
    app.ws_server = _BroadcastWS()

    asyncio.run(app._on_audio_device_select("Mic", "Speaker"))
    app.audio.events.clear()

    asyncio.run(app._on_audio_device_select("Mic", "Speaker"))

    assert app.audio.events == ["set:Mic:Speaker"]


class _HotplugDevices(_FakeDevices):
    """PortAudio snapshot that only sees a new device after reinitialization."""

    def __init__(self) -> None:
        super().__init__()
        self.terminated = 0
        self.initialized = 0
        self.devices = [
            {"name": "Old Mic", "hostapi": 0, "default_samplerate": 44100.0,
             "max_input_channels": 1, "max_output_channels": 0},
        ]

    def _terminate(self) -> None:
        self.terminated += 1

    def _initialize(self) -> None:
        self.initialized += 1
        if self.terminated and not any(
            item["name"] == "New Headset" for item in self.devices
        ):
            self.devices.append(
                {"name": "New Headset", "hostapi": 0, "default_samplerate": 48000.0,
                 "max_input_channels": 2, "max_output_channels": 0}
            )

    def query_devices(self) -> list[dict]:
        return [dict(item) for item in self.devices]


def test_idle_device_list_refreshes_portaudio_snapshot(monkeypatch) -> None:
    """A headset plugged in after startup must appear on the next list request."""
    fake = _HotplugDevices()
    monkeypatch.setattr(audio_mod, "sd", fake)
    engine = audio_mod.AudioEngine()

    listed = engine.available_devices()

    assert fake.terminated == 1
    assert fake.initialized == 1
    assert [item["name"] for item in listed["inputs"]] == ["Old Mic", "New Headset"]


def test_device_list_does_not_reinitialize_portaudio_during_a_call(monkeypatch) -> None:
    """Refreshing the inventory must never cut a live audio stream."""
    fake = _HotplugDevices()
    monkeypatch.setattr(audio_mod, "sd", fake)
    engine = audio_mod.AudioEngine()
    engine._running = True

    engine.available_devices()

    assert fake.terminated == 0
    assert fake.initialized == 0
