"""
companion/audio.py -- Native audio capture and playback via sounddevice.

Handles mic input (TX) and speaker output (RX) using PortAudio via sounddevice.
Converts between ulaw (IAX2 codec) and PCM (native audio format).
Extracts RMS and FFT metadata for browser visualizer.

NOTE: audioop was removed in Python 3.13. We implement ulaw encode/decode
manually using the standard G.711 μ-law companding algorithm.
"""

from __future__ import annotations

import inspect
import logging
import math
import struct
import threading
import time
from typing import Any, Callable, Optional

import numpy as np

try:
    import sounddevice as sd
except ImportError:
    sd = None  # type: ignore[assignment]

from companion.jitter_buffer import JitterBuffer, AudioFrame

logger = logging.getLogger("companion.audio")


def apply_gain(samples: np.ndarray, gain: float) -> np.ndarray:
    """Scale int16 samples without integer wraparound.

    At the default gain of 1.0 the original array is returned unchanged, so
    the established 20 ms capture/playback path keeps its exact byte path.
    """
    if gain == 1.0:
        return samples
    scaled = samples.astype(np.float32) * float(gain)
    return np.clip(scaled, -32768, 32767).astype(np.int16)


def effective_gain(slider: float, boost_db: float = 0.0) -> float:
    """Combine the 0..2 dashboard slider with an additive dB boost.

    The slider keeps its established linear behaviour. The boost supplies the
    large range a weak microphone needs, expressed in dB because audio levels
    are logarithmic. At ``boost_db == 0`` the result is exactly ``slider``, so
    the original byte path is unchanged.
    """
    base = max(0.0, min(2.0, float(slider)))
    if not boost_db:
        return base
    return base * (10.0 ** (float(boost_db) / 20.0))


# Audio constants
RATE = 8000  # ulaw is 8 kHz
FRAMES_PER_BUFFER = 160  # 20 ms at 8000 Hz
DTYPE = "int16"  # 16-bit PCM
ULAW_INPUT_SCALE = 1 / 32768.0  # s16 -> float for RMS

# Input device selection is deliberately explicit. A dashboard choice is used
# exactly as selected; "Automático" follows the OS default. A short RMS probe
# measured whatever noise happened during the sample and could silently swap
# the operator's microphone for a different one, so no probing or fallback
# remains here. A silent device is reopened by check_health(), never replaced.
AUTO_DEVICE = ""  # "Automático": follow the OS default without substitution


def _clean_device_name(value: Any) -> str:
    """Keep a live device name; map "Automático" and malformed values to auto."""
    if not isinstance(value, str):
        return AUTO_DEVICE
    name = value.strip()
    if not name or len(name) > 128 or any(ord(char) < 32 for char in name):
        return AUTO_DEVICE
    if name.casefold() in {"auto", "automático", "automatico"}:
        return AUTO_DEVICE
    return name

# PortAudio can silently stop delivering callbacks on Windows when a Bluetooth
# device sleeps. The stream objects remain non-None, so is_running cannot
# detect it. A stalled callback also stops the other one: both share the same
# callback thread, which is why mic levels and playback die together.
AUDIO_CALLBACK_STALL_S = 3.0
# A device can stay open and keep firing callbacks while delivering silence
# (Windows switches the default input to a sleeping Bluetooth headset). Treat
# sustained near-silence as a dead input and re-resolve the available devices.
SILENT_INPUT_S = 15.0
SILENT_INPUT_RMS = 0.0005
RESTART_COOLDOWN_S = 30.0

# Automatic microphone selection (only when no device is pinned). The OS
# default can open cleanly yet deliver nothing but residual noise, so a silent
# stream is the signal that another input must be tried. No device name or
# index is fixed here: candidates come from the live PortAudio device list.
# The threshold sits just above a dead mic's noise floor (~0.5 LSB) and below
# the quietest working mic measured on real hardware (~2.4 LSB).
AUTO_INPUT_SIGNAL_RMS = 0.00004
AUTO_SIGNAL_FRAMES = 10       # ~200 ms of speech before a mic is locked
AUTO_INPUT_ROTATE_S = 3.0     # keyed silence before trying the next input
AUTO_ROTATE_COOLDOWN_S = 1.0  # let a freshly opened stream produce callbacks

# Visualizer spectrum (S7). Bands are log-spaced across the audible range and
# mapped from a fixed dB full-scale window, so weak input stays visible (S2)
# without touching the raw RMS that still gates TX (S6).
SPECTRUM_BANDS = 16
SPECTRUM_DB_MIN = -82.0
SPECTRUM_DB_MAX = -24.0

# ---------------------------------------------------------------------------
# G.711 μ-law encode/decode (replaces deprecated audioop)
# Based on ITU-T G.711 standard for right-justified 14-bit PCM.
# Decode: y = (-1)^s * [(33 + 2*m) * 2^e - 33]
# Encode: biased = abs(sample) + 33, find segment, extract mantissa.
# ---------------------------------------------------------------------------

_BIAS = 33  # Standard G.711 µ-law bias for right-justified 14-bit PCM
_SEGMENT_ENDS = (0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF)

# Decode table: 256 entries for all possible µ-law byte values.
# G.711 produces 14-bit right-justified PCM; 16-bit linear audio requires a
# two-bit left shift (CPython audioop.c _st_ulaw2linear16: +/-32124 at full
# scale). Emitting the 14-bit value directly made playback 4x too quiet.
_ULAW_DECODE_TABLE: list[int] = []
for _ulaw_byte in range(256):
    _val = ~_ulaw_byte & 0xFF  # invert (µ-law ones-complement)
    _sign = (_val >> 7) & 1
    _exponent = (_val >> 4) & 7
    _mantissa = _val & 0x0F
    _decoded = ((_mantissa * 2 + _BIAS) << _exponent) - _BIAS
    if _sign:
        _decoded = -_decoded
    _ULAW_DECODE_TABLE.append(_decoded << 2)


def ulaw2lin(ulaw_data: bytes) -> bytes:
    """Decode μ-law bytes to 16-bit linear PCM (little-endian).

    Replaces audioop.ulaw2lin(data, 2).
    Standard formula: y = (-1)^s * [(33 + 2*m) * 2^e - 33]
    """
    pcm = bytearray(len(ulaw_data) * 2)
    for i, ulaw_byte in enumerate(ulaw_data):
        pcm[i * 2:i * 2 + 2] = struct.pack("<h", _ULAW_DECODE_TABLE[ulaw_byte])
    return bytes(pcm)


def lin2ulaw(pcm_data: bytes) -> bytes:
    """Encode 16-bit linear PCM (little-endian) to standard G.711 μ-law.

    CPython audioop.c converts a 16-bit sample with ``val >> 18`` (the
    GETSAMPLE32 scale factor is 1<<16) before applying the 14-bit encoder.
    Skipping that shift made every sample ~4x too loud on the wire and
    saturated at 25% of full scale, which is audible as clipping/distortion.
    """
    ulaw = bytearray(len(pcm_data) // 2)
    for i in range(0, len(pcm_data), 2):
        sample = struct.unpack("<h", pcm_data[i:i + 2])[0]

        pcm14 = sample >> 2  # 16-bit int16 -> right-justified 14-bit G.711
        magnitude = abs(pcm14)
        mask = 0x7F if pcm14 < 0 else 0xFF

        magnitude = min(magnitude, 32635) + _BIAS
        seg = next(
            (idx for idx, end in enumerate(_SEGMENT_ENDS) if magnitude <= end),
            len(_SEGMENT_ENDS),
        )
        if seg >= len(_SEGMENT_ENDS):
            ulaw[i // 2] = 0x7F ^ mask
            continue

        mantissa = (magnitude >> (seg + 1)) & 0x0F
        ulaw[i // 2] = ((seg << 4) | mantissa) ^ mask

    return bytes(ulaw)


# ---------------------------------------------------------------------------
# Audio Engine
# ---------------------------------------------------------------------------


class AudioEngine:
    _device_lock_guard = threading.RLock()
    """Manages mic capture and speaker playback via sounddevice.

    Provides callbacks for:
    - TX: captured ulaw frames ready to send
    - RX: received ulaw frames to play
    - Levels: periodic RMS/spectrum metadata for visualizer
    """

    def __init__(
        self,
        input_device: str = "",
        output_device: str = "",
    ) -> None:
        self._input_device = input_device
        self._output_device = output_device

        self._running = False
        self._input_stream: Optional[sd.InputStream] = None
        self._output_stream: Optional[sd.OutputStream] = None
        self._input_rate: int = RATE  # actual input sample rate (may differ from RATE)
        self._output_rate: int = RATE  # actual output sample rate (may differ from RATE)
        self._last_input_callback = 0.0
        self._last_output_callback = 0.0

        # Dashboard-controlled software gain. 1.0 is the existing pipeline.
        self._rx_gain = 1.0
        self._tx_gain = 1.0
        # Additive dB boost for weak microphones. 0 dB keeps the byte path.
        self._tx_boost_db = 0.0

        # Device identity captured when the streams were opened. Compared
        # against a fresh resolution so a changed OS default is picked up.
        self._input_device_id = -1
        self._output_device_id = -1
        # OS defaults observed at stream open. Tracked separately from the
        # auto-probed input so choosing a live mic is not mistaken for a
        # default-device change on every health tick.
        self._default_device_ids = (-1, -1)
        self._input_silent_since = 0.0
        self._last_restart = 0.0

        # One automatic mic decision per call. Populated only when no device is
        # pinned; all candidates come from the live PortAudio device list.
        self._auto_candidates: list[int] = []
        self._auto_index = 0
        self._auto_locked = False
        self._auto_pinned_id = -1
        self._auto_override_id = -1
        self._auto_keyed_since = 0.0
        self._auto_signal_frames = 0
        self._auto_last_rotate = 0.0
        self._auto_internal_restart = False

        # Thread safety for RX queue
        self._lock = threading.Lock()
        self._rx_queue: list[bytes] = []

        # Serializes PortAudio reinitialization used to refresh the hot-plug
        # device snapshot without touching live streams. RLock allows reentrant
        # calls from _start_streams -> _build_auto_candidates.
        self._device_lock = threading.RLock()

        # Jitter buffer for RX
        self._jitter_buffer = JitterBuffer(
            target_delay_ms=60,   # 60ms target delay
            max_delay_ms=200,     # Max 200ms buffer
            min_delay_ms=20,      # Min 20ms
            plc_enabled=True,     # Enable Packet Loss Concealment
            max_plc_frames=3,     # Max 3 consecutive PLC frames
        )
        self._frame_counter: int = 0

        # PTT state is read on the PortAudio input callback thread so the
        # health check can tell intentional silence from a dead input.
        self.is_ptt_active: Optional[Callable[[], bool]] = None

        # Callbacks
        self.on_tx_audio: Optional[Callable[[bytes], None]] = None
        # Receives (rms, spectrum) or (rms, spectrum, direction). The extra
        # argument is optional so pre-existing two-argument hooks keep working.
        self.on_levels: Optional[Callable[..., None]] = None

    def set_gain(self, rx: float = 1.0, tx: float = 1.0) -> None:
        """Set playback (RX) and microphone (TX) software gain.

        The dashboard sliders use 0..2. Values are plain floats read once per
        20 ms callback, so no lock is needed on the PortAudio threads.
        """
        self._rx_gain = max(0.0, min(2.0, float(rx)))
        self._tx_gain = max(0.0, min(2.0, float(tx)))

    def set_tx_boost_db(self, boost_db: float) -> None:
        """Set the additive microphone boost in dB (-30..60).

        Junk and NaN reset to 0 dB so a malformed dashboard value can never
        leave the audio path unexpectedly amplified.
        """
        try:
            value = float(boost_db)
        except (TypeError, ValueError):
            value = 0.0
        if value != value:
            value = 0.0
        self._tx_boost_db = max(-30.0, min(60.0, value))

    def set_devices(self, input_device: str = "", output_device: str = "") -> bool:
        """Remember explicit device names for the next stream start.

        The dashboard selector sends live names, never indices. An empty name
        means "Automático" and follows the OS default. An explicit name is used
        exactly as chosen, with no liveness probe or fallback. Returns True only
        when the choice actually changed, so a reconnect replaying the same
        selection cannot restart a healthy stream.
        """
        input_name = _clean_device_name(input_device)
        output_name = _clean_device_name(output_device)
        changed = (
            input_name != self._input_device or output_name != self._output_device
        )
        self._input_device = input_name
        self._output_device = output_name
        if not changed:
            logger.debug(
                "Audio device selection unchanged: input=%s output=%s",
                input_name or "Automático",
                output_name or "Automático",
            )
            return False
        logger.info(
            "Audio devices selected from dashboard: input=%s output=%s",
            input_name or "Automático",
            output_name or "Automático",
        )
        return True

    def _refresh_audio_devices(self) -> None:
        """Refresh PortAudio's device snapshot; no-op while streams are open.

        PortAudio caches the device list at initialization. On Windows a device
        connected after the companion started never appears in
        ``query_devices()`` until PortAudio is terminated and initialized
        again. The caller holds ``_device_lock``, which ``start()`` and
        ``stop()`` also take, so teardown can never overlap a stream operation.
        """
        if self._running or sd is None:
            return
        terminate = getattr(sd, "_terminate", None)
        initialize = getattr(sd, "_initialize", None)
        if not callable(terminate) or not callable(initialize):
            return
        try:
            terminate()
            initialize()
        except Exception as exc:
            logger.warning("Could not refresh PortAudio device list: %s", exc)
            return
        logger.debug("PortAudio device list refreshed")

    def available_devices(self) -> dict:
        """Return the PC's current input/output devices for the dashboard.

        Duplicate names across host APIs are collapsed: the variant with the
        most channels and highest native sample rate wins, matching the
        preference used by ``_resolve_device``. No hardcoded device name or
        index is involved.
        """
        empty = {
            "inputs": [],
            "outputs": [],
            "input": self._input_device,
            "output": self._output_device,
        }
        if sd is None:
            return empty
        with self._get_device_lock():
            self._refresh_audio_devices()
            try:
                devices = list(sd.query_devices())
                apis = sd.query_hostapis()
            except Exception as exc:
                logger.debug("Cannot enumerate audio devices: %s", exc)
                return empty

        best: dict[tuple[str, str], dict] = {}
        order: dict[tuple[str, str], int] = {}
        for index, dev in enumerate(devices):
            name = str(dev.get("name", "")).strip()
            if not name:
                continue
            api_id = int(dev.get("hostapi", 0))
            try:
                api_name = str(apis[api_id].get("name", "Audio"))
            except (IndexError, KeyError, AttributeError):
                api_name = "Audio"
            channels = int(dev.get("max_input_channels", 0))
            samplerate = float(dev.get("default_samplerate", 0.0))
            for direction, channel_count in (
                ("inputs", channels),
                ("outputs", int(dev.get("max_output_channels", 0))),
            ):
                if channel_count <= 0:
                    continue
                key = (name, direction)
                candidate = {
                    "name": name,
                    "label": f"{api_name} · {name}",
                    "channels": channel_count,
                    "samplerate": samplerate,
                    "index": index,
                }
                current = best.get(key)
                rank = (channel_count, samplerate, -index)
                if current is None or rank > (
                    current["channels"], current["samplerate"], -current["index"]
                ):
                    best[key] = candidate
                order.setdefault(key, len(order))

        listed: dict[str, list[dict]] = {"inputs": [], "outputs": []}
        for key in sorted(order, key=order.get):
            item = best[key]
            listed[key[1]].append({"name": item["name"], "label": item["label"]})
        return {**listed, "input": self._input_device, "output": self._output_device}

    # -- Lifecycle --

    def _get_device_lock(self) -> threading.Lock:
        """Return the device lock, including for partially built test engines."""
        lock = getattr(self, "_device_lock", None)
        if lock is None:
            with AudioEngine._device_lock_guard:
                lock = getattr(self, "_device_lock", None)
                if lock is None:
                    lock = self._device_lock = threading.Lock()
        return lock

    def start(self) -> None:
        """Open audio streams without overlapping a PortAudio refresh."""
        with self._get_device_lock():
            self._start_streams()

    def _start_streams(self) -> None:
        """Open audio streams; caller holds ``_device_lock``."""
        if sd is None:
            logger.warning("sounddevice not installed — audio disabled")
            self._running = False
            return

        # A reconnect must never open a second pair of streams.
        if self._running:
            return
        self._running = True

        # Resolve device IDs once: an explicit input is honored exactly, and
        # "Automático" follows the OS default. The health check resolves the
        # same names so a chosen mic is never mistaken for a default change.
        default_input_id = self._resolve_device(
            self._input_device, is_input=True, log=False
        )
        output_id = self._resolve_device(self._output_device, is_input=False)
        self._default_device_ids = (default_input_id, output_id)

        # A new call starts a fresh automatic decision. Health-driven
        # restarts keep the mic already locked onto a speaking device.
        if not self._auto_internal_restart:
            self._auto_candidates = self._build_auto_candidates(default_input_id)
            self._auto_index = 0
            self._auto_locked = False
            self._auto_pinned_id = -1
            self._auto_override_id = -1
            self._auto_keyed_since = 0.0
            self._auto_signal_frames = 0
            self._auto_last_rotate = 0.0

        input_id = self._pick_input_device()
        logger.info("Using input device: %s", self._describe_device(input_id))
        self._input_device_id = input_id
        self._output_device_id = output_id

        logger.info(
            "Starting audio: input=%s -> %s, output=%s -> %s",
            self._input_device or "system default",
            self._describe_device(input_id),
            self._output_device or "system default",
            self._describe_device(output_id),
        )

        # Input stream (mic) — callback pushes TX audio.
        #
        # Windows exposes one physical mic several times (MME/DirectSound/
        # WASAPI/WDM-KS). If the resolved variant rejects 8 kHz or is invalid,
        # try every other variant of the SAME device before giving up. This is
        # not a mic substitution: no different name or index is considered.
        try:
            def _open_input(device_id: int, samplerate: int):
                blocksize = (
                    FRAMES_PER_BUFFER
                    if samplerate == RATE
                    else max(FRAMES_PER_BUFFER, int(samplerate * 0.02))
                )
                return sd.InputStream(
                    samplerate=samplerate,
                    blocksize=blocksize,
                    device=device_id,
                    channels=1,
                    dtype=DTYPE,
                    callback=self._input_callback,
                )

            candidate_ids = [input_id]
            needle = self._input_device
            if not needle:
                try:
                    needle = str(sd.query_devices(input_id).get("name", ""))
                except Exception:
                    needle = ""
            if needle:
                try:
                    for cand in AudioEngine._rank_device_candidates(
                        needle, list(sd.query_devices()), is_input=True
                    ):
                        if cand not in candidate_ids:
                            candidate_ids.append(cand)
                except Exception:
                    pass

            opened = False
            last_error: Optional[Exception] = None
            for device_id in candidate_ids:
                try:
                    self._input_stream = _open_input(device_id, RATE)
                    self._input_rate = RATE
                    opened = True
                    if device_id != input_id:
                        logger.info(
                            "Opened input variant %s at %d Hz",
                            AudioEngine._describe_device(device_id), RATE,
                        )
                    break
                except Exception as exc:
                    last_error = exc
                    self._input_stream = None

            if not opened:
                native_rate = int(
                    sd.query_devices(input_id).get("default_samplerate", RATE)
                )
                if native_rate > 0 and native_rate != RATE:
                    try:
                        self._input_stream = _open_input(input_id, native_rate)
                        self._input_rate = native_rate
                        opened = True
                        logger.info(
                            "No %d Hz input variant (%s) — using native %d Hz "
                            "with resampling", RATE, last_error, native_rate,
                        )
                    except Exception as exc:
                        last_error = exc
                if not opened:
                    logger.warning("Failed to open input stream: %s", last_error)
                    self._input_stream = None
                    self._input_rate = RATE
            if self._input_stream is not None:
                self._input_stream.start()
        except Exception as exc:
            logger.warning("Failed to open input stream: %s", exc)
            self._input_stream = None
            self._input_rate = RATE

        # Output stream (speaker) — callback pulls RX audio
        try:
            def _open_output(device_id: int, samplerate: int):
                info = sd.query_devices(device_id)
                channels = min(int(info["max_output_channels"]), 2)
                blocksize = (
                    FRAMES_PER_BUFFER
                    if samplerate == RATE
                    else max(FRAMES_PER_BUFFER, int(samplerate * 0.02))
                )
                stream = sd.OutputStream(
                    samplerate=samplerate,
                    blocksize=blocksize,
                    device=device_id,
                    channels=channels,
                    dtype=DTYPE,
                    callback=self._output_callback,
                )
                return stream, channels

            # A Windows device can appear once per host API (MME/DirectSound/
            # WASAPI). The OS-default ranking may pick a variant that rejects
            # 8000 Hz and forces resampling, which adds audible imaging noise.
            # Try every same-named variant at 8000 Hz first so the G.711 audio
            # stays on a native stream; only resample when none accepts it.
            # This holds for a pinned name and for the OS default alike: when
            # no device is pinned, the resolved default's own name is used, so
            # detection stays fully automatic (no hardcoded name or host API).
            candidate_ids = [output_id]
            needle = self._output_device
            if not needle:
                try:
                    needle = str(sd.query_devices(output_id).get("name", ""))
                except Exception:
                    needle = ""
            if needle:
                try:
                    for cand in AudioEngine._rank_device_candidates(
                        needle, list(sd.query_devices()), is_input=False
                    ):
                        if cand not in candidate_ids:
                            candidate_ids.append(cand)
                except Exception:
                    pass

            opened_channels = 0
            last_error: Optional[Exception] = None
            opened = False
            for device_id in candidate_ids:
                try:
                    self._output_stream, opened_channels = _open_output(device_id, RATE)
                    self._output_rate = RATE
                    opened = True
                    if device_id != output_id:
                        logger.info(
                            "Opened %s at %d Hz natively (avoids resampling)",
                            AudioEngine._describe_device(device_id), RATE,
                        )
                    break
                except Exception as rate_exc:
                    last_error = rate_exc
                    self._output_stream = None

            if not opened:
                native_rate = int(
                    sd.query_devices(output_id).get("default_samplerate", RATE)
                )
                if native_rate == RATE:
                    if last_error is not None:
                        raise last_error
                    raise RuntimeError("no output device available")
                logger.info(
                    "No %d Hz output variant (%s) — using native %d Hz with resampling",
                    RATE, last_error, native_rate,
                )
                self._output_stream, opened_channels = _open_output(output_id, native_rate)
                self._output_rate = native_rate

            self._output_stream.start()
            logger.info(
                "Output stream opened: %d channels @ %d Hz",
                opened_channels, self._output_rate,
            )
        except Exception as exc:
            logger.warning("Failed to open output stream: %s", exc)
            self._output_stream = None
            self._output_rate = RATE

        if self._input_stream is None and self._output_stream is None:
            logger.warning("No audio streams opened — audio is disabled")
            self._running = False

        # Seed liveness timestamps so the health check does not flag a fresh
        # start as stalled before the first callback fires.
        now = time.monotonic()
        self._last_input_callback = now
        self._last_output_callback = now
        self._input_silent_since = 0.0
        self._last_restart = now

    def stop(self) -> None:
        """Close audio streams without overlapping a PortAudio refresh."""
        with self._get_device_lock():
            self._stop_streams()

    def _stop_streams(self) -> None:
        """Stop and close audio streams; caller holds ``_device_lock``."""
        if not self._running:
            return
        self._running = False
        self._input_rate = RATE

        if self._input_stream is not None:
            try:
                self._input_stream.stop()
                self._input_stream.close()
            except Exception:
                pass
            self._input_stream = None

        if self._output_stream is not None:
            try:
                self._output_stream.stop()
                self._output_stream.close()
            except Exception:
                pass
            self._output_stream = None

        logger.info("Audio stopped")

    def reset(self) -> None:
        """Discard buffered RX audio so nothing plays after a hangup."""
        self._jitter_buffer.reset()

    def _handle_tx(self, ulaw_payload: bytes) -> None:
        """Forward mic frames for the whole call.

        Runs on the PortAudio input callback thread. The PTT transmit gate
        lives in CompanionSession.send_audio, so quiet periods must never
        stop the stream or suppress frames here.
        """
        if self._running and ulaw_payload:
            self.send_audio(ulaw_payload)

    def check_health(self) -> bool:
        """Reopen streams when a device changes, goes silent or stops firing.

        Called periodically from the main loop. A device disappearing can
        stop callbacks without closing the stream objects, and a Windows
        default-device switch can leave the old stream open but silent.
        Re-resolving here means no fixed device name is ever required.
        Returns True when a restart was attempted.

        Returns
        -------
        bool
            True if the streams were restarted, False when still healthy.
        """
        if not self._running:
            return False

        now = time.monotonic()
        ptt_active = bool(self.is_ptt_active and self.is_ptt_active())

        # Automatic mic selection. Only reachable when the user pinned nothing:
        # an explicit choice is never rotated or replaced. A keyed mic that
        # produces no signal (or never opened at all) is treated as dead and
        # the next input from the live device list is tried. Once speech is
        # seen, the decision is locked for this call.
        auto_mode = not self._input_device
        if auto_mode and not self._auto_locked and ptt_active:
            keyed_silence = (
                self._auto_keyed_since > 0.0
                and now - self._auto_keyed_since > AUTO_INPUT_ROTATE_S
            )
            input_missing = self._input_stream is None
            ready_to_rotate = now - self._auto_last_rotate >= AUTO_ROTATE_COOLDOWN_S
            if (keyed_silence or input_missing) and ready_to_rotate:
                self._rotate_auto_input(now)
                return True

        device_changed = (
            self._default_device_ids[0] >= 0
            and self._current_device_ids() != self._default_device_ids
        )
        # Silence is intentional while listening (PTT up). Restarting on that
        # silence drops RX audio and creates a repeating 30s glitch, so only
        # treat it as a dead input while the operator is actively keyed.
        # When auto mode has locked onto a mic, treat it like a pinned device:
        # silence while keyed is intentional, not a failure.
        input_silent = (
            ptt_active
            and not self._auto_locked
            and self._input_silent_since > 0.0
            and now - self._input_silent_since > SILENT_INPUT_S
        )
        input_stalled = (
            self._input_stream is not None
            and now - self._last_input_callback > AUDIO_CALLBACK_STALL_S
        )
        output_stalled = (
            self._output_stream is not None
            and now - self._last_output_callback > AUDIO_CALLBACK_STALL_S
        )
        if not (device_changed or input_silent or input_stalled or output_stalled):
            return False

        # A broken device can stay broken after a restart; without a cooldown
        # the health loop would tear down the streams every 2 seconds.
        if now - self._last_restart < RESTART_COOLDOWN_S:
            return False

        logger.warning(
            "Audio unhealthy (device_changed=%s, silent=%s, input_stalled=%s, "
            "output_stalled=%s) - re-resolving devices and reopening streams",
            device_changed,
            input_silent,
            input_stalled,
            output_stalled,
        )
        self.stop()
        self.start()
        self._input_silent_since = 0.0
        return True

    def _current_device_ids(self) -> tuple[int, int]:
        """Resolve the devices that would be used by a fresh start().

        Called every health tick, so device logging is suppressed here; the
        restart itself logs the resolved devices through start().
        """
        return (
            self._resolve_device(self._input_device, is_input=True, log=False),
            self._resolve_device(self._output_device, is_input=False, log=False),
        )

    def _build_auto_candidates(self, default_input_id: int) -> list[int]:
        """Return input candidates for automatic mode, best-first.

        Uses the live PortAudio device list and the same ranking as the
        explicit resolver. No hardcoded name or index is ever inserted.
        """
        if sd is None:
            return []
        with self._get_device_lock():
            self._refresh_audio_devices()
            try:
                devices = list(sd.query_devices())
            except Exception as exc:
                logger.debug("Cannot enumerate audio devices for auto mode: %s", exc)
                return []
        # Prefer the OS default first, then remaining same-named variants
        # ranked by channels/rate/index, then other inputs by the same order.
        candidates = []
        if default_input_id >= 0:
            candidates.append(default_input_id)
        # Same-named variants of the default (other host APIs for the same mic).
        if default_input_id >= 0:
            default_name = str(sd.query_devices(default_input_id).get("name", ""))
            for cand in AudioEngine._rank_device_candidates(
                default_name, devices, is_input=True
            ):
                if cand not in candidates:
                    candidates.append(cand)
        # All other input devices, ranked by channels/rate/index (no name filter).
        channel_key = "max_input_channels"
        all_inputs = [
            (i, dev) for i, dev in enumerate(devices)
            if dev.get(channel_key, 0) > 0
        ]
        all_inputs.sort(
            key=lambda item: (
                item[1][channel_key],
                item[1].get("default_samplerate") or 0,
                -item[0],
            ),
            reverse=True,
        )
        for cand, _ in all_inputs:
            if cand not in candidates:
                candidates.append(cand)
        return candidates

    def _rotate_auto_input(self, now: float) -> None:
        """Close current input and open the next automatic candidate."""
        if not self._auto_candidates:
            return
        self._auto_index = (self._auto_index + 1) % len(self._auto_candidates)
        next_id = self._auto_candidates[self._auto_index]
        if next_id == self._input_device_id:
            return
        self._auto_override_id = next_id
        self._auto_last_rotate = now
        self._auto_internal_restart = True
        try:
            self.stop()
            self.start()
        finally:
            self._auto_internal_restart = False

    @property
    def is_running(self) -> bool:
        """Whether audio streams are active."""
        return self._running

    # -- RX: playback (called from session when audio arrives) --

    def play_ulaw(self, ulaw_payload: bytes, ts_ms: int) -> None:
        """Queue received ulaw audio for speaker playback.

        Uses the jitter buffer for reordering, PLC, and adaptive delay.

        Parameters
        ----------
        ulaw_payload : bytes
            ulaw-encoded audio frame (typically 160 bytes = 20ms).
        ts_ms : int
            The frame's IAX2 timestamp, already unwrapped to a monotonic
            32-bit value by IAX2Session. The buffer keys and orders playout
            by it: arrival time cannot be used because Asterisk's steps are
            irregular (20/40 ms measured) and two frames landing in the same
            millisecond would be discarded as duplicates.
        """
        if not self._running or self._output_stream is None:
            return

        import time

        self._frame_counter += 1
        frame = AudioFrame(
            timestamp_ms=ts_ms,
            payload=ulaw_payload,
            received_at=time.monotonic(),
            sequence=self._frame_counter,
        )

        # Add to jitter buffer
        self._jitter_buffer.push(frame)

    # -- TX: capture (called from input callback) --

    def send_audio(self, ulaw_payload: bytes) -> None:
        """Forward mic audio to IAX2 session (called from input callback).

        This is typically called by the input_callback, not directly.
        """
        if self.on_tx_audio and ulaw_payload:
            self.on_tx_audio(ulaw_payload)

    # -- Audio callbacks (sounddevice) --

    def _input_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice when mic data is available.

        Converts PCM int16 -> ulaw and fires on_tx_audio.
        """
        self._last_input_callback = time.monotonic()

        if status:
            logger.debug("Input callback status: %s", status)

        if not self._running or self.on_tx_audio is None:
            return

        # Apply dashboard TX gain only when a slider or the boost moved off
        # their defaults. At 100% and 0 dB the original ndarray path stays
        # byte-for-byte unchanged.
        tx_gain = effective_gain(self._tx_gain, self._tx_boost_db)
        if tx_gain != 1.0:
            indata = apply_gain(indata, tx_gain)

        # Convert PCM int16 -> ulaw
        pcm_bytes = indata.tobytes()
        ulaw_payload = lin2ulaw(pcm_bytes)

        # Emit audio levels for the visualizer, then forward the frame. The
        # transmit gate is the operator's PTT in CompanionSession.send_audio.
        self._emit_levels(ulaw_payload)
        self._handle_tx(ulaw_payload)

        # Automatic mic decision: count frames with real signal while keyed.
        # Only used when no device is pinned, no decision is locked yet,
        # and the operator is actively transmitting.
        auto_mode = not self._input_device
        if auto_mode and not self._auto_locked:
            ptt_active = bool(self.is_ptt_active and self.is_ptt_active())
            if ptt_active:
                if self._auto_keyed_since == 0.0:
                    self._auto_keyed_since = time.monotonic()
                rms, _ = self._compute_levels(ulaw_payload)
                if rms > AUTO_INPUT_SIGNAL_RMS:
                    self._auto_signal_frames += 1
                    if self._auto_signal_frames >= AUTO_SIGNAL_FRAMES:
                        self._auto_locked = True
                        self._auto_pinned_id = self._input_device_id
                        logger.info(
                            "Automatic mic locked to %s after %d speech frames",
                            self._describe_device(self._input_device_id),
                            self._auto_signal_frames,
                        )
                else:
                    # Keep the silence timer for check_health rotation.
                    if self._input_silent_since == 0.0:
                        self._input_silent_since = time.monotonic()
            else:
                # Listening clears the keyed timer and signal count.
                self._auto_keyed_since = 0.0
                self._auto_signal_frames = 0

    def _output_callback(
        self,
        outdata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice when speaker needs data.
        
        Pulls ulaw from jitter buffer, converts to PCM int16, fills outdata.
        Handles mono and stereo output. When the device runs at a native rate
        different from RATE (e.g. WASAPI at 44100/48000), resamples each frame.
        """
        self._last_output_callback = time.monotonic()

        if status:
            logger.debug("Output callback status: %s", status)

        # Get next frame from jitter buffer. Each ulaw frame is 160 bytes
        # = 160 samples at RATE (8000 Hz) = 20 ms of audio.
        ulaw_payload: Optional[bytes] = self._jitter_buffer.pop()

        if ulaw_payload is not None:
            # Feed the visualizer from the received payload before playback.
            self._emit_levels(ulaw_payload, direction="rx")

            # Convert ulaw -> PCM int16 (mono) at RATE (8000 Hz)
            pcm_bytes = ulaw2lin(ulaw_payload)
            mono_data = np.frombuffer(pcm_bytes, dtype=np.int16).reshape(-1, 1)

            # RX gain is skipped entirely at 100% so existing playback bytes
            # are not resampled or reallocated on every 20 ms frame.
            if self._rx_gain != 1.0:
                mono_data = apply_gain(mono_data, self._rx_gain)

            if self._output_rate != RATE:
                # Device runs at a different rate: resample to fill the buffer
                mono_data = self._resample(mono_data, frames)

            # Fill the output buffer
            available = len(mono_data)
            if available >= frames:
                chunk = mono_data[:frames]
            else:
                # Pad with silence if we came up short
                chunk = np.zeros((frames, 1), dtype=np.int16)
                chunk[:available] = mono_data

            if outdata.shape[1] == 2:
                outdata[:, 0] = chunk[:, 0]  # Left
                outdata[:, 1] = chunk[:, 0]  # Right
            else:
                outdata[:] = chunk
        else:
            # No data — silent frame
            outdata.fill(0)

    def _resample(self, mono_data: np.ndarray, target_frames: int) -> np.ndarray:
        """Linear-interpolation resample from RATE to the output device rate.

        Called only when ``_output_rate != RATE`` (e.g. WASAPI at 44100/48000).
        Input is int16 mono at 8000 Hz; output is int16 mono at the device
        rate, sized to fill ``target_frames`` samples.
        """
        src_len = len(mono_data)
        if src_len == 0:
            return np.zeros((target_frames, 1), dtype=np.int16)

        ratio = self._output_rate / RATE
        # Number of source samples needed to produce target_frames at device rate
        src_needed = int(round(target_frames / ratio))
        src_needed = max(src_needed, 1)

        src_indices = np.linspace(0, src_len - 1, src_needed, dtype=np.float64)
        src_values = mono_data[:, 0].astype(np.float64)
        resampled = np.interp(
            np.linspace(0, src_needed - 1, target_frames),
            src_indices,
            src_values,
        )
        return np.clip(resampled, -32768, 32767).astype(np.int16).reshape(-1, 1)

    # -- Level computation --

    def _emit_levels(self, ulaw_payload: bytes, direction: str = "tx") -> float:
        """Compute RMS/spectrum, track input silence on TX and fire callback.

        Both directions share this path so the existing on_levels hook remains
        the single level source for main.py; only the direction tag differs.
        """
        rms, spectrum = self._compute_levels(ulaw_payload)

        # A stalled callback is already covered by AUDIO_CALLBACK_STALL_S, but
        # a sleeping device can keep firing with all-zero frames. Track that
        # separately so check_health() can re-resolve the available devices.
        # RX playback delivers received audio, so it must never affect the
        # microphone's silence timer.
        if direction == "tx":
            ptt_active = bool(self.is_ptt_active and self.is_ptt_active())
            # Silence is expected while listening. If it kept aging there,
            # the first keyed health tick would see 15+ seconds of silence
            # and reopen the streams exactly when TX starts, dropping the
            # first frames. Only count silence that happens while keyed.
            if not ptt_active or rms >= SILENT_INPUT_RMS:
                self._input_silent_since = 0.0
            elif self._input_silent_since == 0.0:
                self._input_silent_since = time.monotonic()

        if self.on_levels is None:
            return rms

        try:
            self._call_on_levels(self.on_levels, rms, spectrum, direction)
        except Exception:
            pass  # Don't crash audio thread on callback errors
        return rms

    @staticmethod
    def _call_on_levels(
        callback: Callable[..., None],
        rms: float,
        spectrum: list[float],
        direction: str,
    ) -> None:
        """Invoke on_levels with every supported arity.

        Older hooks take ``(rms, spectrum)`` (or just ``(rms)``); newer hooks
        also accept ``direction``. Inspection avoids misreading an exception
        raised inside the callback as a signature mismatch and calling it
        twice. Introspection failures fall back to the legacy two-argument
        call.
        """
        try:
            params = inspect.signature(callback).parameters.values()
            positional = [
                p for p in params
                if p.kind in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                )
            ]
            accepts_varargs = any(
                p.kind is inspect.Parameter.VAR_POSITIONAL for p in params
            )
        except (TypeError, ValueError):
            logger.debug(
                "Could not inspect on_levels callback %r; falling back to legacy "
                "two-argument call",
                callback,
            )
            callback(rms, spectrum)
            return

        if accepts_varargs or len(positional) >= 3:
            callback(rms, spectrum, direction)
        elif len(positional) == 1:
            callback(rms)
        else:
            callback(rms, spectrum)

    @staticmethod
    def _compute_levels(ulaw_payload: bytes) -> tuple[float, list[float]]:
        """Compute raw linear RMS and a real 16-band spectrum from ulaw audio.

        Returns ``(rms, spectrum)``. ``rms`` stays the raw linear 0..1 value
        that drives TX wake/sleep (S6); ``spectrum`` holds 16 log-spaced
        frequency bands in 0..1, mapped from a fixed -70..-20 dBFS window so a
        weak tone remains visible without any adaptive scaling (S2, S7).
        """
        empty_spectrum = [0.0] * SPECTRUM_BANDS
        if not ulaw_payload:
            return 0.0, empty_spectrum

        # Decode ulaw -> s16 PCM
        try:
            pcm = ulaw2lin(ulaw_payload)
        except Exception:
            return 0.0, empty_spectrum

        samples = struct.unpack(f"<{len(pcm) // 2}h", pcm)
        if not samples:
            return 0.0, empty_spectrum

        # Raw linear RMS. This formula is deliberately byte-for-byte the one
        # used before the FFT work: display scaling must not leak into TX gating.
        sum_sq = sum(s * s for s in samples)
        rms = math.sqrt(sum_sq / len(samples)) / 32768.0
        rms = min(rms, 1.0)

        n = len(samples)
        # Hann window limits leakage so a single tone lights its own band
        # instead of smearing across all 16. The real FFT is already provided
        # by numpy, which the companion requires.
        values = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
        window = np.hanning(n)
        magnitudes = np.abs(np.fft.rfft(values * window))

        # Normalize by the window's coherent gain so a full-scale sine reads
        # ~32768 counts (0 dBFS). The dB window is fixed, not adaptive.
        coherent_gain = float(window.sum()) / 2.0
        if coherent_gain <= 0.0:
            return rms, empty_spectrum
        amplitude = magnitudes / coherent_gain
        dbfs = 20.0 * np.log10(np.maximum(amplitude / 32768.0, 1e-12))

        # Map each FFT bin to one log-spaced band. Skip DC (bin 0) so a DC
        # offset cannot light the lowest band. A per-band max keeps a tone
        # visible even when its band spans several bins.
        resolution_hz = RATE / n
        min_hz = max(resolution_hz, 1.0)
        max_hz = max(min_hz * 2.0, RATE / 2.0)
        edges = np.geomspace(min_hz, max_hz, num=SPECTRUM_BANDS + 1)
        freqs = np.fft.rfftfreq(n, d=1.0 / RATE)
        band_index = np.searchsorted(edges, freqs, side="right") - 1

        bands = np.full(SPECTRUM_BANDS, -np.inf)
        for bin_idx in range(1, len(freqs)):
            band = int(band_index[bin_idx])
            if 0 <= band < SPECTRUM_BANDS:
                bands[band] = max(bands[band], float(dbfs[bin_idx]))

        spectrum = np.clip(
            (bands - SPECTRUM_DB_MIN) / (SPECTRUM_DB_MAX - SPECTRUM_DB_MIN),
            0.0,
            1.0,
        )
        # -inf (empty band) clips to 0; nan_to_num keeps the contract total.
        spectrum = np.nan_to_num(spectrum, nan=0.0, neginf=0.0, posinf=1.0)
        # Perceptual lift: voice has low energy per band on short 20ms frames.
        # Keep 0/1 endpoints, but make quiet speech visible.
        spectrum = np.sqrt(spectrum)
        return rms, [float(value) for value in spectrum]

    # -- Helpers --

    @staticmethod
    def _describe_device(index: int) -> str:
        """Human-readable device description for startup logs."""
        if sd is None or index < 0:
            return f"id={index}"
        try:
            dev = sd.query_devices(index)
            api = sd.query_hostapis()[dev["hostapi"]]["name"]
            return (
                f"{index}: [{api}] {dev['name']!r} "
                f"in={dev['max_input_channels']} out={dev['max_output_channels']}"
            )
        except Exception:
            return f"id={index}"

    def _pick_input_device(self) -> int:
        """Return the chosen microphone without probing or substitution.

        A dashboard selection is used exactly as selected. The companion never
        swaps it for a device that happened to be louder during a short sample:
        that measured room noise, not the operator's intent, and could silently
        reassign a microphone reserved for another purpose. "Automático" simply
        follows the OS default. A silent device is reopened by check_health(),
        which re-resolves the same choice instead of changing it.

        In automatic mode with a health-driven override, the next candidate is
        used exactly once; the subsequent start() will rebuild candidates and
        the locked mic will be the override target.
        """
        if self._auto_override_id >= 0:
            return self._auto_override_id
        return self._resolve_device(self._input_device, is_input=True, log=False)

    @staticmethod
    def _rank_device_candidates(name: str, devices: list, is_input: bool) -> list[int]:
        """Return device indices matching ``name``, best-first.

        Uses the same ranking as ``_resolve_device`` (exact name, channel
        count, native sample rate, lower index). A single physical device can
        be exposed once per Windows host API under one name, so the output
        opener walks this order to prefer a variant that opens natively
        instead of falling back to resampling.
        """
        needle = str(name or "").strip().lower()
        if not needle:
            return []
        channel_key = "max_input_channels" if is_input else "max_output_channels"
        matches = [
            (index, dev)
            for index, dev in enumerate(devices)
            if needle in str(dev.get("name", "")).lower()
            and dev.get(channel_key, 0) > 0
        ]
        matches.sort(
            key=lambda item: (
                str(item[1]["name"]).lower() == needle,
                item[1][channel_key],
                item[1].get("default_samplerate") or 0,
                -item[0],
            ),
            reverse=True,
        )
        return [index for index, _ in matches]

    @staticmethod
    def _resolve_device(name: str, is_input: bool, log: bool = True) -> int:
        """Resolve a configured device to a sounddevice device ID.

        An empty or unmatched name falls back to the OS default device, so a
        fresh install works with any microphone brand. A numeric index or a
        name substring can pin a specific device when the user needs to.
        Pass log=False for frequent health-check polls.
        """
        if sd is None:
            return 0

        kind = "input" if is_input else "output"
        try:
            devices = list(sd.query_devices())
        except Exception as exc:
            logger.warning("Cannot enumerate audio devices: %s", exc)
            return 0

        def has_channels(dev: dict) -> bool:
            key = "max_input_channels" if is_input else "max_output_channels"
            return dev.get(key, 0) > 0

        def valid(index: object) -> bool:
            return (
                isinstance(index, int)
                and 0 <= index < len(devices)
                and has_channels(devices[index])
            )

        # sounddevice exposes the OS default as an _InputOutputPair (indexable,
        # but not a tuple/list), or as a single value when both sides were set
        # to the same device. Index first, fall back for scalar defaults.
        configured_default = sd.default.device
        try:
            default_id = configured_default[0 if is_input else 1]
        except (TypeError, IndexError):
            default_id = configured_default
        if not valid(default_id):
            default_id = next(
                (i for i, dev in enumerate(devices) if has_channels(dev)), 0
            )

        if not name:
            if log:
                logger.info(
                    "Using system default %s device: %s",
                    kind,
                    AudioEngine._describe_device(default_id),
                )
            return default_id

        # Explicit numeric index (allowed, but not required).
        try:
            index = int(name)
        except ValueError:
            index = None
        if index is not None:
            if valid(index):
                return index
            if log:
                logger.warning(
                    "Configured %s device index %s is invalid — using system default: %s",
                    kind, name, AudioEngine._describe_device(default_id),
                )
            return default_id

        # Name substring. Prefer exact name, then more channels (stereo over
        # mono hands-free profiles), then higher native sample rate.
        needle = name.strip().lower()
        candidates = [
            (i, dev) for i, dev in enumerate(devices)
            if needle in dev["name"].lower() and has_channels(dev)
        ]
        if not candidates:
            if log:
                logger.warning(
                    "Device '%s' not found — using system default: %s",
                    name, AudioEngine._describe_device(default_id),
                )
            return default_id

        channel_key = "max_input_channels" if is_input else "max_output_channels"
        chosen = max(
            candidates,
            key=lambda item: (
                item[1]["name"].lower() == needle,
                item[1][channel_key],
                item[1].get("default_samplerate") or 0,
                -item[0],
            ),
        )
        if len(candidates) > 1 and log:
            logger.info(
                "%d devices match '%s': %s — using %s. Set %s_device to an exact "
                "name or index to pin one.",
                len(candidates), name,
                ", ".join(AudioEngine._describe_device(i) for i, _ in candidates),
                AudioEngine._describe_device(chosen[0]), kind,
            )
        return chosen[0]

    def get_jitter_stats(self) -> dict:
        """Return jitter buffer statistics for monitoring."""
        return self._jitter_buffer.get_stats()

    def get_audio_stats(self) -> dict:
        """Return audio engine statistics."""
        return {
            "running": self._running,
            "input_stream": self._input_stream is not None,
            "output_stream": self._output_stream is not None,
            "jitter_buffer": self.get_jitter_stats(),
        }

    def log_jitter_stats(self) -> None:
        """Log jitter buffer statistics for debugging."""
        stats = self.get_jitter_stats()
        logger.info(
            "JitterBuffer stats: received=%d, played=%d, dropped=%d, plc=%d, "
            "buffer_size=%d, target_delay=%dms, jitter=%.1fms",
            stats["frames_received"],
            stats["frames_played"],
            stats["frames_dropped"],
            stats["frames_plc"],
            stats["buffer_size"],
            stats["target_delay_ms"],
            stats["current_jitter_ms"],
        )
