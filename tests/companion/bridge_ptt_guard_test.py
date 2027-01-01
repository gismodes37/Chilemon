"""Nobody may leave the node transmitting.

The bridge keys with a DTMF toggle, so every way of losing the operator has to
end in '#'. The last tests run the real WebSocket handler against a fake call.

Run with: python -m pytest tests/companion/bridge_ptt_guard_test.py -q
"""

from __future__ import annotations

import asyncio
import json

import pytest

from app.Services.WebRTCBridge.ptt import AUDIO_GAP, DROP, REKEY, SEND, PttGate


def test_second_operator_cannot_key_talk_or_release() -> None:
    gate = PttGate()
    assert gate.key("a", 0)
    assert not gate.key("b", 1)
    assert gate.audio("b", 1) == DROP
    assert not gate.release("b")
    assert gate.active
    assert gate.release("a")
    assert gate.key("b", 2)


def test_silence_releases_and_returning_audio_keys_again() -> None:
    gate = PttGate()
    gate.key("a", 0)
    assert gate.audio("a", 1) == SEND
    assert gate.expired(1 + AUDIO_GAP - 0.1) is None
    assert gate.expired(1 + AUDIO_GAP)
    assert not gate.active
    assert gate.audio("a", 4) == REKEY
    assert gate.audio("a", 4.1) == SEND
    assert gate.release("a")
    assert gate.audio("a", 5) == DROP


def test_time_limit_needs_the_button_released() -> None:
    gate = PttGate(max_seconds=10)
    gate.key("a", 0)
    gate.audio("a", 9.9)
    assert gate.expired(10)
    assert gate.audio("a", 10.1) == DROP
    assert not gate.release("a")
    assert gate.key("a", 11)


def test_silence_does_not_restart_the_time_limit() -> None:
    gate = PttGate(max_seconds=10)
    gate.key("a", 0)
    gate.expired(3)
    assert gate.audio("a", 9) == REKEY
    assert gate.expired(10)
    assert gate.audio("a", 10.1) == DROP


def test_lost_call_forgets_the_operator() -> None:
    gate = PttGate()
    gate.key("a", 0)
    gate.reset()
    assert gate.audio("a", 1) == DROP
    assert gate.key("b", 1)


class _Call:
    callno = 1

    def __init__(self) -> None:
        self.tones: list[str] = []

    def send_dtmf(self, digit: str) -> bool:
        self.tones.append(digit)
        return True

    def send_voice(self, _ulaw: bytes) -> bool:
        return True

    def send_hangup(self) -> None:
        self.tones.append("hangup")


async def _session(scenario, monkeypatch) -> list[str]:
    web = pytest.importorskip("aiohttp.web")
    from aiohttp import ClientSession

    from app.Services.WebRTCBridge import authz, server

    monkeypatch.setenv("WEBRTC_SECRET", "s")
    monkeypatch.setenv("AMI_PASS", "x")
    bridge = server.WebRTCBridgeApp(server.BridgeConfig())
    call = bridge._active_call = _Call()
    bridge._last_audio_time = asyncio.get_running_loop().time()
    app = web.Application()
    app.router.add_get("/ws", bridge.handle_ws)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    url = f"http://127.0.0.1:{port}/ws?token=u:{authz._sign('s', 'u')}"
    async with ClientSession() as http:
        phone, other = await http.ws_connect(url), await http.ws_connect(url)
        await scenario(phone, other)
        tones = list(call.tones)
        await other.close()
    bridge._cancel_grace_period()
    await runner.cleanup()
    return tones


async def _send(ws, **message) -> None:
    await ws.send_str(json.dumps(message))
    await asyncio.sleep(0.1)


def test_lost_phone_is_released_with_another_client_connected(monkeypatch) -> None:
    async def scenario(phone, _other) -> None:
        await _send(phone, type="ptt", action="key")
        phone._response.connection.transport.abort()
        await asyncio.sleep(0.3)

    assert asyncio.run(_session(scenario, monkeypatch)) == ["*", "#"]


def test_silent_phone_is_taken_off_the_air(monkeypatch) -> None:
    async def scenario(phone, _other) -> None:
        await _send(phone, type="ptt", action="key")
        await asyncio.sleep(AUDIO_GAP + 0.5)

    assert asyncio.run(_session(scenario, monkeypatch)) == ["*", "#"]


def test_second_phone_does_not_toggle_the_first_off(monkeypatch) -> None:
    async def scenario(phone, other) -> None:
        await _send(phone, type="ptt", action="key")
        await _send(other, type="ptt", action="key")
        await _send(other, type="dtmf", digit="*")
        await _send(other, type="ptt", action="unkey")
        await _send(phone, type="audio_tx", data="00" * 1280, rate=16000)

    assert asyncio.run(_session(scenario, monkeypatch)) == ["*"]
