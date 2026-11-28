"""
Contract for dashboard-controlled volume in the companion.

The working audio pipeline must stay byte-identical at the default 100%.
Gain is applied only when a slider asks for something else, and Windows
endpoint volume is optional so a missing dependency cannot break startup.

Run with: python -m pytest tests/companion/volume_control_test.py -v
"""

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
COMPANION = ROOT / "companion"


def test_default_gain_leaves_the_existing_pipeline_untouched():
    from companion.audio import AudioEngine, apply_gain

    engine = AudioEngine()
    assert engine._rx_gain == 1.0
    assert engine._tx_gain == 1.0

    samples = np.array([[-32768], [-1], [0], [1], [32767]], dtype=np.int16)
    assert apply_gain(samples, 1.0) is samples
    assert apply_gain(samples, 1.0).tobytes() == samples.tobytes()


def test_apply_gain_scales_and_clamps_without_wrapping():
    from companion.audio import apply_gain

    samples = np.array([[1000], [20000], [-20000]], dtype=np.int16)
    boosted = apply_gain(samples, 2.0)
    assert boosted.dtype == np.int16
    assert boosted[0, 0] == 2000
    assert boosted[1, 0] == 32767
    assert boosted[2, 0] == -32768

    lowered = apply_gain(samples, 0.5)
    assert lowered[1, 0] == 10000
    assert lowered[2, 0] == -10000


def test_set_gain_accepts_and_clamps_slider_range():
    from companion.audio import AudioEngine

    engine = AudioEngine()
    engine.set_gain(rx=0.35, tx=1.75)
    assert engine._rx_gain == 0.35
    assert engine._tx_gain == 1.75

    engine.set_gain(rx=-4, tx=99)
    assert engine._rx_gain == 0.0
    assert engine._tx_gain == 2.0


def test_callbacks_use_gain_only_when_it_is_not_default():
    audio = (COMPANION / "audio.py").read_text(encoding="utf-8")
    input_cb = audio.split("def _input_callback(")[1].split("def _output_callback(")[0]
    output_cb = audio.split("def _output_callback(")[1].split("# -- Level computation")[0]

    assert "effective_gain(self._tx_gain, self._tx_boost_db)" in input_cb
    assert "if tx_gain != 1.0:" in input_cb
    assert "apply_gain(indata, tx_gain)" in input_cb
    assert "self._rx_gain != 1.0" in output_cb
    assert "apply_gain(mono_data, self._rx_gain)" in output_cb


def test_ws_server_has_an_additive_volume_message():
    server = (COMPANION / "ws_server.py").read_text(encoding="utf-8")
    assert 'MSG_VOLUME = "volume"' in server
    assert "self.on_volume" in server
    assert "msg_type == MSG_VOLUME" in server
    assert "_clamp_volume" in server


def test_main_wires_windows_volume_with_software_fallback():
    main = (COMPANION / "main.py").read_text(encoding="utf-8")
    assert "windows_volume" in main
    assert "self.ws_server.on_volume = self._on_volume" in main
    assert "def _on_volume(" in main
    assert "set_levels(" in main
    assert "self.audio.set_gain(" in main


def test_windows_volume_module_is_optional_and_never_raises(monkeypatch):
    win = (COMPANION / "windows_volume.py").read_text(encoding="utf-8")
    assert "sys.platform" in win
    assert "pycaw" in win
    assert "def set_levels(" in win
    assert "return False" in win

    from companion import windows_volume

    # Never touch the real OS endpoint in a test. Simulate "no control
    # available": the call must be a safe no-op.
    monkeypatch.setattr(windows_volume, "_controls", lambda: None)
    assert windows_volume.set_levels(mic=0.5, speaker=0.5) is False


def test_windows_mic_control_uses_activate(monkeypatch):
    """The mic is a raw IMMDevice, so its volume needs Activate, not QueryInterface."""
    import sys
    import types

    from companion import windows_volume

    class FakeIface:
        _iid_ = "IAudioEndpointVolume"

    class FakeVolume:
        def QueryInterface(self, iface):
            assert iface is FakeIface
            return "mic-control"

    class FakeMic:
        def __init__(self):
            self.activated = []

        def Activate(self, iid, ctx, unknown):
            self.activated.append((iid, ctx))
            return FakeVolume()

        def QueryInterface(self, iface):
            raise RuntimeError("E_NOINTERFACE")

    class FakeSpeaker:
        @property
        def EndpointVolume(self):
            return "speaker-control"

        def QueryInterface(self, iface):
            raise RuntimeError("E_NOINTERFACE")

    mic = FakeMic()

    class FakeAudioUtilities:
        @staticmethod
        def GetMicrophone():
            return mic

        @staticmethod
        def GetSpeakers():
            return FakeSpeaker()

    package = types.ModuleType("pycaw")
    package.__path__ = []
    pycaw = types.ModuleType("pycaw.pycaw")
    pycaw.AudioUtilities = FakeAudioUtilities
    pycaw.IAudioEndpointVolume = FakeIface
    comtypes = types.ModuleType("comtypes")
    comtypes.CLSCTX_ALL = 1
    monkeypatch.setitem(sys.modules, "pycaw", package)
    monkeypatch.setitem(sys.modules, "pycaw.pycaw", pycaw)
    monkeypatch.setitem(sys.modules, "comtypes", comtypes)
    monkeypatch.setattr(windows_volume.sys, "platform", "win32")

    assert windows_volume._controls() == ("mic-control", "speaker-control")
    assert mic.activated == [("IAudioEndpointVolume", 1)]
