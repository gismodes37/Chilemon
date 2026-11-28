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

    engine.set_devices(" Mic ", "Speaker")
    assert engine._input_device == "Mic"
    assert engine._output_device == "Speaker"
    assert engine.available_devices()["input"] == "Mic"

    engine.set_devices("", "")
    assert engine._input_device == "" and engine._output_device == ""


class _FakeAudioEngine:
    def __init__(self, running: bool) -> None:
        self._running = running
        self.events: list[str] = []

    @property
    def is_running(self) -> bool:
        return self._running

    def set_devices(self, input_device: str, output_device: str) -> None:
        self.events.append(f"set:{input_device}:{output_device}")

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
