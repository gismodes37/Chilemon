import asyncio
import time

import numpy as np

import companion.audio as a
from companion.jitter_buffer import AudioFrame
from companion.ws_server import WSServer, _clamp_volume
from companion import windows_volume as wv
import companion.main as m


def test_default_does_not_touch_byte_path(monkeypatch):
    e = a.AudioEngine()
    e._running = True
    e.on_tx_audio = lambda p: None
    e._emit_levels = lambda p, direction="tx": 0.0
    got = []
    e._handle_tx = lambda p, rms: got.append(p)

    def boom(*args, **kw):
        raise AssertionError("apply_gain called at 100%")

    monkeypatch.setattr(a, "apply_gain", boom)
    indata = np.arange(160, dtype=np.int16).reshape(-1, 1)
    e._input_callback(indata, 160, None, None)
    assert got == [a.lin2ulaw(indata.tobytes())]

    payload = a.lin2ulaw(indata.tobytes())
    e2 = a.AudioEngine()
    e2._emit_levels = lambda p, direction="tx": 0.0
    e2._jitter_buffer.push(AudioFrame(0, payload, time.monotonic(), 0))
    out = np.zeros((160, 1), dtype=np.int16)
    e2._output_callback(out, 160, None, None)
    assert out.tobytes() == np.frombuffer(
        a.ulaw2lin(payload), dtype=np.int16
    ).tobytes()


def test_dB_boost_extends_gain_without_touching_default_path(monkeypatch):
    e = a.AudioEngine()
    assert e._tx_boost_db == 0.0
    e.set_gain(tx=2.0)
    e.set_tx_boost_db(40.0)
    assert a.effective_gain(2.0, 40.0) > 50.0

    applied = []
    monkeypatch.setattr(
        a,
        "apply_gain",
        lambda samples, gain: applied.append(gain) or samples,
    )
    e._running = True
    e.on_tx_audio = lambda p: None
    e._emit_levels = lambda p, direction="tx": 0.0
    e._handle_tx = lambda p, rms: None
    indata = np.arange(160, dtype=np.int16).reshape(-1, 1)
    e._input_callback(indata, 160, None, None)
    assert applied and applied[-1] > 50.0

    e.set_tx_boost_db(-999)
    assert e._tx_boost_db == -30.0
    e.set_tx_boost_db(float("nan"))
    assert e._tx_boost_db == 0.0


def test_clamp_and_dispatch():
    for raw, want in [
        (0, 0.0),
        (2, 2.0),
        (-1, 0.0),
        (99, 2.0),
        ("x", 1.0),
        (None, 1.0),
        (float("nan"), 1.0),
        (float("inf"), 2.0),
    ]:
        assert _clamp_volume(raw) == want

    server = WSServer()
    calls = []
    server.on_volume = lambda rx, tx, boost: calls.append((rx, tx, boost))
    for message, want in [
        ('{"type":"volume"}', (1.0, 1.0, 0.0)),
        ('{"type":"volume","rx":-1,"tx":99}', (0.0, 2.0, 0.0)),
        ('{"type":"volume","rx":"x","tx":null}', (1.0, 1.0, 0.0)),
        ('{"type":"volume","rx":NaN,"tx":Infinity}', (1.0, 2.0, 0.0)),
    ]:
        asyncio.run(server._handle_message(None, message))
        assert calls[-1] == want


def test_volume_dB_boost_dispatch():
    server = WSServer()
    calls = []
    server.on_volume = lambda rx, tx, boost: calls.append((rx, tx, boost))
    for message, want in [
        ('{"type":"volume"}', (1.0, 1.0, 0.0)),
        ('{"type":"volume","txBoostDb":40}', (1.0, 1.0, 40.0)),
        ('{"type":"volume","txBoostDb":999}', (1.0, 1.0, 60.0)),
        ('{"type":"volume","txBoostDb":-999}', (1.0, 1.0, -30.0)),
        ('{"type":"volume","txBoostDb":"x"}', (1.0, 1.0, 0.0)),
    ]:
        asyncio.run(server._handle_message(None, message))
        assert calls[-1] == want


def test_volume_replay_flag_is_forwarded():
    """A replayed saved volume must reach the app as a replay, not a slider move."""
    server = WSServer()
    calls = []
    server.on_volume = lambda rx, tx, boost, replay=False: calls.append(
        (rx, tx, boost, replay)
    )
    asyncio.run(
        server._handle_message(None, '{"type":"volume","rx":1.0,"replay":true}')
    )
    assert calls[-1] == (1.0, 1.0, 0.0, True)

    asyncio.run(server._handle_message(None, '{"type":"volume","rx":0.5}'))
    assert calls[-1] == (0.5, 1.0, 0.0, False)


def test_windows_volume_noop_and_clamp(monkeypatch):
    monkeypatch.setattr(wv, "_controls", lambda: None)
    assert wv.set_levels(0.5, 0.5) is False

    class Control:
        def __init__(self):
            self.values = []

        def SetMasterVolumeLevelScalar(self, value, context):
            self.values.append(value)

    mic, speaker = Control(), Control()
    monkeypatch.setattr(wv, "_controls", lambda: (mic, speaker))
    assert wv.set_levels(2, -1) is True
    assert (mic.values, speaker.values) == ([1.0], [0.0])
    assert wv.set_levels("x", 0.5) is False


def test_on_volume_os_then_software(monkeypatch):
    gains = []
    boosts = []

    class Audio:
        def set_gain(self, rx, tx):
            gains.append((rx, tx))

        def set_tx_boost_db(self, boost_db):
            boosts.append(boost_db)

    class App:
        audio = Audio()

    monkeypatch.setattr(
        m.windows_volume, "set_levels", lambda mic, speaker: True
    )
    m.CompanionApp._on_volume(App(), 0.5, 1.5, 40.0)
    assert gains[-1] == (1.0, 1.5)
    assert boosts[-1] == 40.0

    monkeypatch.setattr(
        m.windows_volume, "set_levels", lambda mic, speaker: False
    )
    m.CompanionApp._on_volume(App(), 0.5, 1.5, 0.0)
    assert gains[-1] == (0.5, 1.5)
    assert boosts[-1] == 0.0


def test_on_volume_replay_does_not_touch_windows_levels(monkeypatch):
    """Replaying saved settings on connect must leave the OS volume alone."""
    os_calls = []
    gains = []
    boosts = []

    class Audio:
        def set_gain(self, rx, tx):
            gains.append((rx, tx))

        def set_tx_boost_db(self, boost_db):
            boosts.append(boost_db)

    class App:
        audio = Audio()

    monkeypatch.setattr(
        m.windows_volume,
        "set_levels",
        lambda mic, speaker: os_calls.append((mic, speaker)) or True,
    )

    m.CompanionApp._on_volume(App(), 1.0, 0.85, 28.0, replay=True)
    assert os_calls == [], "a replay must not force the speaker to 100%"
    assert gains[-1] == (1.0, 0.85)
    assert boosts[-1] == 28.0

    # An explicit slider move still applies the OS endpoint level.
    m.CompanionApp._on_volume(App(), 0.5, 0.85, 28.0)
    assert os_calls == [(0.85, 0.5)]
