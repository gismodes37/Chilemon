"""
Minimal IAX2 Protocol Handler — RFC 5456 subset for phone endpoint.

Implements only the frames needed for a WebRTC ↔ Asterisk bridge:

- Registration:  REGREQ / REGACK / REGREL
- Call setup:    NEW / NEWACK / ACCEPT / ANSWER
- Voice:         Mini frames (4-byte header + ulaw payload)
- DTMF:          Full frame with DTMF subclass
- Control:       RINGING / ANSWER / HANGUP

Architecture
------------
``IAX2Session`` manages a single UDP transport to Asterisk port 4569.
It is async-safe (asyncio) and emits received audio frames via a callback.

Frame Format (12-byte full header, per RFC 5456 §4.2)
-----------------------------------
Offset  Size  Field        Description
0       2     src          F-bit (bit 15 = 0 for full frames) + source callno (bits 14-0)
2       2     dst          R-bit (bit 15 = 0 for non-retransmit) + dest callno (bits 14-0)
4       4     timestamp    Milliseconds since session start
8       1     oseqno       Outbound sequence number
9       1     iseqno       Inbound sequence number
10      1     frametype    IAX frame type (DTMF=0x01, VOICE=0x02, CONTROL=0x04, IAX=0x05)
11      1     c_subclass   C-bit (bit 7) + subclass (bits 6-0)

Mini Frame (4 bytes, F=1)
-------------------------
Offset  Size  Field        Description
0       2     type         F=1 (bit 15) + destination call number (bits 14-0)
2       2     ts_low       Low 16 bits of timestamp
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import struct
import time
from typing import Callable, Optional, Awaitable

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# IAX2 Constants
# ---------------------------------------------------------------------------

# -- Frame types (byte 10 of full header) --
# NOTE: chan_iax2 uses DIFFERENT frame type values than RFC 5456 §8.2.
# We must match chan_iax2's values (not the RFC) for interoperability.
#   chan_iax2:  0x01=DTMF  0x02=VOICE  0x03=VIDEO  0x04=CONTROL  0x05=TEXT  0x06=IAX
#   RFC 5456:   0x01=DTMF  0x02=res    0x03=CTRL  0x04=res      0x05=TEXT  0x06=IAX
IAX_TYPE_DTMF = 0x01
IAX_TYPE_VOICE = 0x02
IAX_TYPE_CONTROL = 0x04
IAX_TYPE_IAX = 0x06   # IAX Control

# -- IAX control subclasses (IAX_TYPE_IAX, RFC 5456 §8.4) --
IAX_CMD_NEW = 0x01
IAX_CMD_PING = 0x02
IAX_CMD_PONG = 0x03
IAX_CMD_ACK = 0x04
IAX_CMD_HANGUP = 0x05
IAX_CMD_REJECT = 0x06
IAX_CMD_ACCEPT = 0x07
IAX_CMD_AUTHREQ = 0x08
IAX_CMD_AUTHREP = 0x09
IAX_CMD_INVAL = 0x0A
IAX_CMD_LAGRQ = 0x0B
IAX_CMD_LAGRP = 0x0C
IAX_CMD_REGREQ = 0x0D
IAX_CMD_REGAUTH = 0x0E
IAX_CMD_REGACK = 0x0F
IAX_CMD_REGREJ = 0x10
IAX_CMD_REGREL = 0x11
IAX_CMD_VNAK = 0x12    # Voice NAK — peer rejected a frame, retransmit
IAX_CMD_TXCNT = 0x13   # Attended-transfer control (never counts towards iseqno)
IAX_CMD_TXACC = 0x14   # Transmit Accept — Asterisk accepted our ACCEPT

# IAX control frames that chan_iax2 never counts towards the receive
# sequence number (chan_iax2.c, iax2_process_rx_command: "Increment unless
# it's an ACK or VNAK"). Counting any of these desynchronises the call.
NO_SEQ_ADVANCE_SUBCLASSES = frozenset({
    IAX_CMD_ACK,
    IAX_CMD_INVAL,
    IAX_CMD_VNAK,
    IAX_CMD_TXCNT,
    IAX_CMD_TXACC,
})
# Asterisk extension (not in RFC 5456): challenge/response used to prove the
# caller can receive at its source address. chan_iax2/iax2.h defines
# IAX_COMMAND_CALLTOKEN = 40. NOTE: this is NOT REGAUTH (0x0E = 14).
IAX_CMD_CALLTOKEN = 0x28

# -- Control subclasses (IAX_TYPE_CONTROL, RFC 5456 §8.3) --
CONTROL_RINGING = 0x03
CONTROL_ANSWER = 0x04

# -- Information Element types (RFC 5456, IANA registry) --
IE_CALLED_NUMBER = 0x01   # Number/extension being called
IE_CALLING_NUMBER = 0x02  # Calling number
IE_CALLING_ANI = 0x03     # Calling ANI for billing
IE_CALLING_NAME = 0x04    # Name of caller
IE_CALLED_CONTEXT = 0x05  # Context for number
IE_USERNAME = 0x06        # Username for authentication
IE_PASSWORD = 0x07        # Password for authentication
IE_CAPABILITY = 0x08      # Actual CODEC capability
IE_FORMAT = 0x09          # Desired CODEC format
IE_LANGUAGE = 0x0A        # Desired language
IE_VERSION = 0x0B         # Protocol version
IE_AUTHMETHODS = 0x0E     # Authentication method(s) bitmask
IE_CHALLENGE = 0x0F       # Challenge data for MD5/RSA
IE_MD5_RESULT = 0x10      # MD5 challenge result
IE_RSA_RESULT = 0x11      # RSA challenge result
IE_CAUSE = 0x16           # Cause
IE_DATETIME = 0x1F        # Date/Time
IE_CALLINGPRES = 0x26     # Calling presentation
IE_CALLINGTON = 0x27      # Calling type of number
IE_CALLINGTNS = 0x28      # Calling transit network select
IE_CAUSECODE = 0x2A       # Hangup cause code
IE_CODEC_PREFS = 0x2D     # CODEC Negotiation
IE_CALLTOKEN = 0x36       # CallToken for ASL3 auth

# -- Codec IDs --
CODEC_ULAW = 0x04  # g711u / PCM ulaw

# -- DTMF digit bytes (subclass value for IAX_TYPE_DTMF) --
DTMF_DIGITS: dict[str, int] = {
    "0": 0x30, "1": 0x31, "2": 0x32, "3": 0x33,
    "4": 0x34, "5": 0x35, "6": 0x36, "7": 0x37,
    "8": 0x38, "9": 0x39, "*": 0x2A, "#": 0x23,
    "A": 0x41, "B": 0x42, "C": 0x43, "D": 0x44,
}

# -- Call state constants (for IAX2Call) --
CALL_STATE_IDLE = 0
CALL_STATE_CALLING = 1
CALL_STATE_ACTIVE = 2
CALL_STATE_HUNGUP = 3

# Maximum retries for registration
MAX_REG_RETRIES = 3
REG_TIMEOUT = 5.0
CALL_SETUP_TIMEOUT = 15.0
CALL_ANSWER_TIMEOUT = 3.0  # brief wait for ANSWER before treating call as active

# Registration call number convention
REG_CALLNO = 0x8000

# Dedicated callno for POKE/PONG qualify exchange — must not collide
# with REG_CALLNO or user callno range (0x0001-0x7FFE)
POKE_CALLNO = 0x7FFE


# ---------------------------------------------------------------------------
# IE builder
# ---------------------------------------------------------------------------

def _make_ie(ie_type: int, value: bytes | str) -> bytes:
    """Build an IAX2 Information Element (Type-Length-Value)."""
    if isinstance(value, str):
        value = value.encode("utf-8")
    return struct.pack("!BB", ie_type, len(value)) + value


def _parse_ies(payload: bytes) -> dict[int, bytes]:
    """Parse IAX2 Information Elements from a payload into a dict."""
    ies: dict[int, bytes] = {}
    offset = 0
    while offset + 2 <= len(payload):
        ie_type = payload[offset]
        ie_len = payload[offset + 1]
        if offset + 2 + ie_len > len(payload):
            break
        ies[ie_type] = payload[offset + 2: offset + 2 + ie_len]
        offset += 2 + ie_len
    return ies


# ---------------------------------------------------------------------------
# IAX2 Session
# ---------------------------------------------------------------------------

class _SessionProtocol(asyncio.DatagramProtocol):
    """UDP protocol for :class:`IAX2Session`.

    A write error reaches here through ``error_received`` (asyncio keeps
    the socket open and just drops the frame), so the failure must be
    remembered on the session or the transport stays dead forever.
    """

    def __init__(self, owner: IAX2Session) -> None:
        self._owner = owner

    def datagram_received(self, data: bytes, addr) -> None:  # type: ignore[type-untyped]
        self._owner._on_datagram(data)

    def error_received(self, exc: Exception) -> None:
        logger.error("IAX2 transport error: [%s] %s", type(exc).__name__, exc)
        self._owner._on_transport_error(exc)


class IAX2Session:
    """Async IAX2 phone endpoint session.

    Parameters
    ----------
    host : str
        Asterisk IAX2 bind address (default: 127.0.0.1).
    port : int
        Asterisk IAX2 UDP port (default: 4569).
    username : str
        IAX2 phone extension username (matches iax.conf).
    password : str
        IAX2 phone extension secret.
    """

    STATE_IDLE = 0
    STATE_REGISTERING = 1
    STATE_REGISTERED = 2
    STATE_CALLING = 3
    STATE_ACTIVE = 4

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4569,
        username: str = "webrtc-bridge",
        password: str = "",
        local_addr: tuple[str, int] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.local_addr = local_addr

        self._transport: Optional[asyncio.DatagramTransport] = None
        # Set by error_received when a send/recv on the UDP socket fails.
        # Windows invalidates a connected UDP socket across sleep/resume
        # (WSAEINVAL on every later send), and asyncio keeps the dead
        # socket, so without a rebuild every later call fails forever.
        self._transport_error: bool = False
        self._state = self.STATE_IDLE

        # Source call numbers
        self._reg_callno = REG_CALLNO & 0x7FFF
        self._callno: int = 0x0001
        self._dest_callno: int = 0

        # Sequence tracking (per-callno — each call gets its own)
        self._oseqno: int = 0
        self._iseqno: int = 0

        # Dedicated callno + sequence for qualify POKE/PONG
        # Must NOT share the main _oseqno/_callno to avoid polluting
        # Asterisk's per-call sequence state for user-initiated calls.
        self._poke_callno: int = POKE_CALLNO
        self._poke_oseqno: int = 0
        self._poke_iseqno: int = 0

        # Timestamp base
        self._start_ts: float = 0.0

        # Registration retry
        self._reg_retries: int = 0

        # Async response synchronisation
        self._response_event = asyncio.Event()
        self._response_data: Optional[str] = None
        self._ignore_retransmit: bool = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

        # Inbound call state (set when Asterisk calls our registered phone)
        self._inbound_called_num: str = ""

        # Call authentication state (AUTHREQ → AUTHREP flow)
        self._call_auth_challenge: Optional[bytes] = None

        # Whether the full VOICE frame declaring the codec has been sent.
        # chan_iax2 keeps voiceformat=0 until it sees one; while it is 0,
        # every mini frame triggers iax2_vnak() and the call dies.
        self._voice_format_sent: bool = False

        # Monotonic 32-bit RX timestamp. Mini frames carry only 16 bits, so
        # the full VOICE frame anchors the timeline and each mini frame
        # contributes a forward delta. Per-call: cleared in start_call.
        self._rx_ts32: Optional[int] = None

        # Last outbound media timestamp (ms, 32-bit IAX2 space). It steps by
        # payload duration so back-to-back buffers keep a uniform 20 ms
        # timeline, and snaps to the wall clock across a PTT silence gap so
        # chan_iax2 does not resync the next key. Reset in start_call.
        self._tx_media_ts: int = 0

        # Last NEW target — lets a CallToken challenge re-send the identical
        # NEW without the caller having to supply the numbers again.
        self._called_number: str = ""
        self._caller_number: str = ""

        # -- Public callbacks --
        # RX audio callback. Carries the frame's IAX2 timestamp (unwrapped
        # to a monotonic 32-bit value) — the jitter buffer orders and times
        # playout by it.
        self.on_audio_frame: Optional[Callable[[bytes, int], Awaitable[None]]] = None
        self.on_disconnect: Optional[Callable[[], Awaitable[None]]] = None
        self.on_inbound_call: Optional[Callable[[str], Awaitable[None]]] = None

    # -- Properties --

    @property
    def is_registered(self) -> bool:
        return self._state >= self.STATE_REGISTERED

    @property
    def in_call(self) -> bool:
        return self._state >= self.STATE_ACTIVE

    @property
    def state(self) -> int:
        return self._state

    # -- Transport lifecycle --

    async def connect(self) -> None:
        """Open UDP transport to Asterisk IAX2 port.

        If a previous transport died (``error_received`` flagged it), the
        stale socket is closed and a fresh one is created instead: a
        connected UDP socket invalidated by a Windows sleep/resume fails
        every later send with WSAEINVAL.
        """
        if self._transport is not None and not self._transport_error:
            return

        if self._transport is not None:
            logger.warning(
                "Rebuilding IAX2 transport after error -> %s:%s",
                self.host, self.port,
            )
            try:
                self._transport.close()
            except Exception:
                pass
            self._transport = None
        self._transport_error = False

        self._loop = asyncio.get_running_loop()
        self._start_ts = time.monotonic()

        try:
            kwargs: dict = {
                "protocol_factory": lambda: _SessionProtocol(self),
                "remote_addr": (self.host, self.port),
            }
            if self.local_addr is not None:
                kwargs["local_addr"] = self.local_addr

            self._transport, _ = await self._loop.create_datagram_endpoint(
                **kwargs,
            )
            if self.local_addr:
                logger.info(
                    "IAX2 transport open -> %s:%s (bound to %s:%d)",
                    self.host, self.port, *self.local_addr,
                )
            else:
                logger.info(
                    "IAX2 transport open -> %s:%s", self.host, self.port
                )
        except OSError as exc:
            raise ConnectionError(
                f"Cannot connect IAX2 to {self.host}:{self.port}: {exc}"
            ) from exc

    def _on_transport_error(self, exc: Exception) -> None:
        """Remember a UDP transport failure so the next setup rebuilds it."""
        self._transport_error = True

    async def close(self) -> None:
        """Tear down: hang up, unregister, close transport."""
        if self.in_call:
            await self.hangup_call()
        if self.is_registered:
            await self.unregister()
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        self._state = self.STATE_IDLE
        logger.info("IAX2 session closed")

    # -- Registration --

    async def register(self, timeout: float = REG_TIMEOUT) -> bool:
        """Register the phone extension with Asterisk.

        Returns True on success (REGACK received).
        Raises PermissionError on REGREJ, TimeoutError on timeout.
        """
        if self.is_registered:
            return True

        await self.connect()

        self._state = self.STATE_REGISTERING
        self._reg_retries = 0

        while self._reg_retries < MAX_REG_RETRIES:
            self._response_event.clear()
            self._response_data = None
            self._send_regreq()
            self._oseqno = (self._oseqno + 1) & 0xFF

            try:
                await asyncio.wait_for(
                    self._response_event.wait(), timeout=timeout
                )
            except asyncio.TimeoutError:
                self._reg_retries += 1
                logger.warning(
                    "REGREQ timeout (%d/%d)",
                    self._reg_retries,
                    MAX_REG_RETRIES,
                )
                continue

            if self._response_data == "REGACK":
                self._state = self.STATE_REGISTERED
                logger.info("IAX2 registered as '%s'", self.username)
                return True

            if self._response_data == "REGREJ":
                self._state = self.STATE_IDLE
                raise PermissionError(
                    "IAX2 registration rejected by Asterisk"
                )

        raise TimeoutError("IAX2 registration failed after all retries")

    async def unregister(self) -> None:
        """Send REGREL to release the phone extension."""
        if self._state >= self.STATE_REGISTERED:
            self._send_regrel()
            self._state = self.STATE_IDLE
            logger.info("IAX2 unregistered")

    # -- Call management --

    async def start_call(self, called_number: str, caller_number: str = "") -> bool:
        """Place a call to *called_number* via phone context.

        Sends NEW → waits for NEWACK → considers call active.
        With ASL3 Rpt(), Asterisk accepts the call (ACCEPT/NEWACK) but
        may not send a separate ANSWER frame — treat NEWACK as success.
        We also briefly wait for ANSWER in case Asterisk sends one.

        *caller_number* is the numeric caller ID to send. AllStar's app_rpt
        rejects connections with non-numeric or empty caller IDs, so this
        MUST be a string of digits. Defaults to digits extracted from
        the username if not provided.
        """
        if not self.is_registered:
            raise RuntimeError("Cannot call: not registered")

        # Rebuild a transport that died since the previous attempt
        # (Windows sleep/resume invalidates the connected UDP socket).
        await self.connect()

        # Default caller_number: extract digits from username
        if not caller_number:
            caller_number = "".join(c for c in self.username if c.isdigit()) or "0"

        # Use a fresh call number each time to avoid conflicts with
        # stale Asterisk channels that still reference the old callno
        next_callno = self._callno + 1
        if next_callno > 0x7FFE:
            next_callno = 0x0001
        self._callno = next_callno
        self._dest_callno = 0
        self._call_auth_challenge = None  # Clear stale auth state
        # Each call re-negotiates voiceformat on Asterisk's side, so the
        # full VOICE frame announcing the codec must be sent again.
        self._voice_format_sent = False
        # The RX unwrap anchor belongs to the previous call's timeline.
        self._rx_ts32 = None
        # New call = new media timeline: clear the last-tx guard so the first
        # full VOICE frame can adopt the current wall-clock timestamp.
        self._tx_media_ts = 0
        self._state = self.STATE_CALLING

        # --- NEW ---
        self._response_event.clear()
        self._response_data = None
        self._send_new(called_number, caller_number)
        if self._transport_error:
            # sendto failed synchronously (asyncio delivers an immediate
            # write failure through error_received before sendto returns):
            # the NEW never hit the wire, so rebuild the socket and resend
            # it once with the same callno and sequence numbers.
            await self.connect()
            self._send_new(called_number, caller_number)
            if self._transport_error:
                self._state = self.STATE_REGISTERED
                raise RuntimeError(
                    "IAX2 transport is unusable — cannot send NEW"
                )
        self._oseqno = (self._oseqno + 1) & 0xFF

        try:
            await asyncio.wait_for(
                self._response_event.wait(), timeout=CALL_SETUP_TIMEOUT
            )
        except asyncio.TimeoutError:
            self._state = self.STATE_REGISTERED
            raise TimeoutError("Call setup timeout (no NEWACK)")

        # NEWACK received — call is accepted by Asterisk
        logger.info(
            "Call to %s accepted (dest_callno=%d) — waiting briefly for ANSWER",
            called_number, self._dest_callno,
        )

        # --- Brief wait for ANSWER (retransmissions are ignored) ---
        self._response_event.clear()
        self._response_data = None
        self._ignore_retransmit = True  # ignore ACCEPT retransmissions

        try:
            await asyncio.wait_for(
                self._response_event.wait(), timeout=CALL_ANSWER_TIMEOUT
            )
        except asyncio.TimeoutError:
            # No ANSWER received — call is still active (ASL3 Rpt() doesn't always send ANSWER)
            logger.info(
                "No ANSWER received within %.1fs — call considered active",
                CALL_ANSWER_TIMEOUT,
            )
            self._state = self.STATE_ACTIVE
            self._ignore_retransmit = False
            return True

        self._ignore_retransmit = False

        if self._response_data == "ANSWER":
            logger.info("Call to %s answered (dest_callno=%d)", called_number, self._dest_callno)
            self._state = self.STATE_ACTIVE
            return True

        if self._response_data == "HANGUP":
            logger.error("Call to %s rejected by Asterisk (HANGUP during ANSWER wait)", called_number)
            self._state = self.STATE_REGISTERED
            return False

        logger.warning("Call result: %s — treating as connected", self._response_data)
        self._state = self.STATE_ACTIVE
        return True

    async def hangup_call(self) -> None:
        """Hang up the active IAX2 call."""
        if self._state < self.STATE_CALLING:
            return
        self._send_hangup()
        self._oseqno = (self._oseqno + 1) & 0xFF
        self._state = self.STATE_REGISTERED
        self._dest_callno = 0
        logger.info("Call hung up")

    # -- DTMF and Voice --

    def send_dtmf(self, digit: str) -> bool:
        """Send a single DTMF digit via full frame.

        *digit* must be one of ``0-9*A-D#``.
        Returns True if queued, False if not in a call.
        """
        if not self.in_call:
            logger.warning("Cannot send DTMF: not in a call")
            return False

        d = DTMF_DIGITS.get(digit)
        if d is None:
            logger.warning("Invalid DTMF digit: %r", digit)
            return False

        self._send_full_frame(
            dest_callno=self._dest_callno,
            frametype=IAX_TYPE_DTMF,
            subclass=d,
        )
        # DTMF is a full frame chan_iax2 counts towards iseqno.
        self._oseqno = (self._oseqno + 1) & 0xFF
        logger.debug("DTMF sent: %s", digit)
        return True

    def send_dtmf_string(self, digits: str) -> None:
        """Send a string of DTMF digits sequentially (fire-and-forget)."""
        for d in digits:
            self.send_dtmf(d)

    def _next_tx_media_ts(self, payload_ms: int) -> int:
        """Return the next 32-bit IAX2 media timestamp for outbound voice.

        Consecutive frames advance by the payload duration (160 bytes = 20 ms
        at 8 kHz). PortAudio on Windows can deliver two buffers inside the
        same wall-clock millisecond; stepping by 1 ms there would pack 20 ms
        of audio into 1 ms of media timeline, so chan_iax2 plays the frames
        back-to-back and fills the rest of the window with silence. The
        timeline must stay uniform regardless of callback jitter.

        During PTT silence no frames are sent, so the payload counter freezes
        while Asterisk's wall clock keeps moving and the next key would land
        seconds late and trip ``Resyncing the jb``. When the wall clock is
        ahead by more than one payload, snap forward and let the jitter buffer
        resync once, then resume uniform stepping. A signed delta keeps this
        correct while payload stepping is temporarily ahead of the clock (the
        pre-roll burst flushes several buffered frames at once).
        """
        now_ms = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        step = max(1, payload_ms)
        delta = (now_ms - self._tx_media_ts) & 0xFFFFFFFF
        if delta >= 0x80000000:
            delta -= 0x100000000
        if delta > step:
            self._tx_media_ts = now_ms
        else:
            self._tx_media_ts = (self._tx_media_ts + step) & 0xFFFFFFFF
        return self._tx_media_ts

    def send_voice(self, ulaw_payload: bytes) -> bool:
        """Send ulaw audio as a mini voice frame.

        The FIRST voice frame of a call is a full frame carrying the codec
        bitfield: chan_iax2 keeps ``pvt->voiceformat = 0`` until it receives
        one, and while it is 0 every mini frame hits
        ``ast_debug(1, "Received mini frame before first full voice frame")``
        followed by ``iax2_vnak()``, so the call dies in a VNAK storm. That
        full frame carries this first audio chunk too, so nothing is lost.

        Parameters
        ----------
        ulaw_payload : bytes
            ulaw-encoded audio (20 ms = 160 bytes recommended).

        Returns True if sent, False if not in a call.
        """
        if not self.in_call:
            return False

        if not self._voice_format_sent:
            self._voice_format_sent = True
            # The codec-announcing full frame carries the first audio chunk.
            # Its ts shares the wall clock with DTMF and every later frame,
            # including frames sent after a silence gap.
            frame_ts = self._next_tx_media_ts(len(ulaw_payload) // 8)
            self._send_full_frame(
                dest_callno=self._dest_callno,
                frametype=IAX_TYPE_VOICE,
                subclass=CODEC_ULAW,  # AST_FORMAT_ULAW = 1ULL << 2
                payload=ulaw_payload,
                c=0,
                ts=frame_ts,
            )
            # chan_iax2 increments iseqno on this full frame.
            self._oseqno = (self._oseqno + 1) & 0xFF
            return True

        # Uniform payload stepping, with a wall-clock catch-up after silence.
        ts_low = self._next_tx_media_ts(len(ulaw_payload) // 8) & 0xFFFF

        # Mini frame (RFC 5456 §8.1.2): the F bit MUST be 0 and the 15-bit
        # field carries the SOURCE call number. chan_iax2 builds it exactly
        # this way — `mh->callno = htons(fr->callno)` with no 0x8000 flag.
        type_field = self._callno & 0x7FFF
        mini = struct.pack("!HH", type_field, ts_low)
        logger.debug("TX mini frame: ts=%d len=%d", ts_low, len(ulaw_payload))
        self._transport_send(mini + ulaw_payload)
        return True

    # -- Internal: frame builders --

    def _send_regreq(self) -> None:
        payload = (
            _make_ie(IE_USERNAME, self.username)  # IE 0x01 — username / called number
            + _make_ie(IE_CALLING_NAME, self.username)  # IE 0x03 — calling name
            + _make_ie(IE_PASSWORD, self.password)
        )
        self._send_full_frame(
            dest_callno=0,
            src_callno=self._reg_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_REGREQ,
            payload=payload,
        )

    def _send_regrel(self) -> None:
        self._send_full_frame(
            dest_callno=0,
            src_callno=self._reg_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_REGREL,
        )

    def _send_new(
        self,
        called_number: str,
        caller_number: str = "",
        calltoken: bytes | None = None,
    ) -> None:
        """Send a NEW frame establishing a call.

        *calltoken* is the token echoed back from an Asterisk CallToken
        challenge. The first NEW sends an empty IE to advertise CallToken
        support (chan_iax2 handle_call_token Case 1); a challenge then
        requires re-sending this same NEW with the token filled in (Case 2).

        IE_USERNAME is mandatory: without it Asterisk cannot run
        find_user()/check_access() and the call would never land in the
        peer's configured context.
        """
        # Remember the target so a CallToken challenge can re-send an
        # identical NEW without waiting for the caller to supply it again.
        self._called_number = called_number
        self._caller_number = caller_number

        token = b"" if calltoken is None else calltoken
        payload = (
            _make_ie(IE_VERSION, struct.pack("!H", 2))  # RFC 5456 §6.2.2 — MUST be first
            + _make_ie(IE_CALLED_NUMBER, called_number)
            + _make_ie(IE_CALLING_NUMBER, caller_number)
            + _make_ie(IE_USERNAME, self.username)
            + _make_ie(IE_FORMAT, struct.pack("!I", CODEC_ULAW))
            + _make_ie(IE_CALLTOKEN, token)  # empty = "I support CallTokens"
        )
        self._send_full_frame(
            dest_callno=0,
            src_callno=self._callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_NEW,
            payload=payload,
        )

    def _send_authrep(self) -> None:
        """Send AUTHREP with MD5(challenge + password).

        Called after receiving AUTHREQ during call setup.

        chan_iax2 authenticate_verify() computes the digest and then formats
        it as a 32-character ASCII hex string before comparing:

            for (x = 0; x < 16; x++)
                sprintf(requeststr + (x << 1), "%02hhx", digest[x]);
            if (!strcasecmp(requeststr, md5secret)) ...

        so IE_MD5_RESULT MUST carry that hex string. Sending the raw 16-byte
        digest can never match and Asterisk re-challenges until the call dies.

        The challenge comes from IE_CHALLENGE, IE_CALLTOKEN, or the raw
        AUTHREQ payload.
        """
        if self._call_auth_challenge is None:
            logger.error("_send_authrep: no challenge stored")
            return

        md5_input = self._call_auth_challenge + self.password.encode("utf-8")
        md5_hex = hashlib.md5(md5_input).hexdigest()

        payload = _make_ie(IE_MD5_RESULT, md5_hex)
        self._send_full_frame(
            dest_callno=self._dest_callno,
            src_callno=self._callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_AUTHREP,
            payload=payload,
        )
        # AUTHREP is an ordinary full frame: chan_iax2 increments iseqno on
        # it, so our counter must advance too. A stale value makes every
        # later frame look out-of-order (acked-and-dropped, or VNAK).
        self._oseqno = (self._oseqno + 1) & 0xFF
        logger.debug(
            "AUTHREP sent: challenge_hex=%s md5=%s",
            self._call_auth_challenge.hex(),
            md5_hex,
        )

    # -- Inbound call helpers (Asterisk calls the registered phone) --

    def accept_inbound(self) -> None:
        """Send ACCEPT frame for an inbound call."""
        if self._dest_callno == 0:
            logger.warning("accept_inbound: no dest_callno (no inbound call)")
            return
        self._send_full_frame(
            dest_callno=self._dest_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_ACCEPT,
        )
        logger.debug("ACCEPT sent for inbound call (dest_callno=%d)", self._dest_callno)

    def answer_inbound(self) -> None:
        """Send ANSWER control frame for an inbound call."""
        if self._dest_callno == 0:
            logger.warning("answer_inbound: no dest_callno (no inbound call)")
            return
        self._send_full_frame(
            dest_callno=self._dest_callno,
            frametype=IAX_TYPE_CONTROL,
            subclass=CONTROL_ANSWER,
        )
        self._state = self.STATE_ACTIVE
        logger.info("ANSWER sent for inbound call — STATE_ACTIVE")

    @staticmethod
    def _parse_called_number(payload: bytes) -> str:
        """Extract IE_CALLED_NUMBER from NEW frame payload."""
        offset = 0
        while offset + 2 <= len(payload):
            ie_type = payload[offset]
            ie_len = payload[offset + 1]
            if offset + 2 + ie_len > len(payload):
                break
            ie_value = payload[offset + 2: offset + 2 + ie_len]
            if ie_type == IE_CALLED_NUMBER:
                return ie_value.decode("utf-8", errors="replace")
            offset += 2 + ie_len
        return ""

    def _send_hangup(self) -> None:
        payload = _make_ie(IE_CAUSE, struct.pack("!B", 16))
        self._send_full_frame(
            dest_callno=self._dest_callno,
            src_callno=self._callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_HANGUP,
            payload=payload,
        )

    def _send_ack(self, dest_callno: int, src_callno: int) -> None:
        """Send ACK frame (C=0, no payload).

        C=0 is critical — Asterisk's chan_iax2 marks C=1 IAX frames as
        ``Subclass: Unknown`` and immediately hangs up.
        """
        self._send_full_frame(
            dest_callno=dest_callno,
            src_callno=src_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_ACK,
            c=0,
        )

    def _send_pong(self, dest_callno: int, src_callno: int,
                    ts: int | None = None) -> None:
        """Send PONG, optionally echoing a received timestamp for RTT."""
        self._send_full_frame(
            dest_callno=dest_callno,
            src_callno=src_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_PONG,
            ts=ts,
        )
        # In-call PONG is a full frame chan_iax2 counts (only ACK/INVAL/
        # TX* are exempt), so advance the counter. Qualify POKE has its own
        # sequence space and goes through _send_poke_pong instead.
        self._oseqno = (self._oseqno + 1) & 0xFF

    def _send_poke_pong(self, dest_callno: int, ts: int) -> None:
        """Send PONG for qualify POKE using dedicated callno + sequence.

        Uses _poke_callno and _poke_oseqno so qualify frames never
        pollute the per-call sequence state of user-initiated calls.
        """
        self._send_full_frame(
            dest_callno=dest_callno,
            src_callno=self._poke_callno,
            frametype=IAX_TYPE_IAX,
            subclass=IAX_CMD_PONG,
            ts=ts,
            oseqno=self._poke_oseqno,
            iseqno=self._poke_iseqno,
        )
        self._poke_oseqno = (self._poke_oseqno + 1) & 0xFF

    def _send_full_frame(
        self,
        dest_callno: int,
        frametype: int,
        subclass: int,
        payload: bytes = b"",
        src_callno: Optional[int] = None,
        c: int = 0,
        ts: int | None = None,
        oseqno: int | None = None,
        iseqno: int | None = None,
    ) -> None:
        """Build and send a full IAX2 frame (12-byte header + payload).

        If ts is provided, use it verbatim (for PONG/LAGRP RTT echo).
        Otherwise generate a fresh timestamp.

        oseqno / iseqno override the instance counters when provided
        (used by qualify PONG which has its own per-callno sequence).
        """
        src = self._callno if src_callno is None else src_callno
        if ts is None:
            ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF

        # Per RFC 5456 §4.2:
        # Word 0: F(bit15) + source call number(bits14-0)
        # NOTE: Asterisk (chan_iax2) uses F=1 for full frames (non-standard).
        # We match Asterisk's convention for interoperability.
        first_word = 0x8000 | (src & 0x7FFF)
        # Word 1: R(bit15) + destination call number(bits14-0)
        # R=0 because this is NOT a retransmission
        second_word = dest_callno & 0x7FFF
        # c_subclass: C (bit 7) + subclass (bits 6-0)
        cs = ((c & 1) << 7) | (subclass & 0x7F)

        use_oseq = self._oseqno if oseqno is None else oseqno
        use_iseq = self._iseqno if iseqno is None else iseqno

        header = struct.pack(
            "!HHIBBBB",
            first_word,
            second_word,
            ts,
            use_oseq & 0xFF,
            use_iseq & 0xFF,
            frametype & 0xFF,
            cs & 0xFF,
        )
        logger.debug(
            "TX frame: type=0x%02X subclass=0x%02X dst=%d src=%d len=%d",
            frametype, subclass, dest_callno, src, len(payload),
        )
        self._transport_send(header + payload)

    def _transport_send(self, data: bytes) -> None:
        if self._transport is not None:
            self._transport.sendto(data)

    # -- Internal: datagram receiver --

    def _on_datagram(self, data: bytes) -> None:
        """Parse incoming datagram and dispatch."""
        if len(data) < 4:
            return

        # Check F bit (bit 15 of first uint16)
        type_field = struct.unpack("!H", data[:2])[0]
        f = (type_field >> 15) & 1

        if f:
            # F=1 → Full frame (Asterisk convention, opposite of RFC 5456)
            self._on_full_frame(data)
        else:
            # F=0 → Mini frame (voice, 4-byte header)
            self._on_mini_frame(data)

    def _unwrap_rx_ts(self, ts16: int) -> int:
        """Expand a mini frame's 16-bit timestamp into a monotonic 32-bit one.

        chan_iax2 puts ``ts & 0xFFFF`` in mini frames, so past 65.5 s of a
        call the value wraps back towards 0. The full VOICE frame carries
        the full 32-bit timestamp and anchors the timeline; every mini
        frame then contributes only its forward delta.
        """
        if self._rx_ts32 is None:
            # Joined mid-call with no full frame yet — anchor here.
            self._rx_ts32 = ts16
            return ts16

        delta = (ts16 - (self._rx_ts32 & 0xFFFF)) & 0xFFFF
        if delta <= 0x8000:
            self._rx_ts32 += delta
        else:
            # Negative step: reordering, not a wrap.
            self._rx_ts32 -= 0x10000 - delta
        return self._rx_ts32

    def _on_mini_frame(self, data: bytes) -> None:
        """Handle incoming mini frame (voice from Asterisk)."""
        # Mini header is 4 bytes
        if len(data) < 4:
            return

        type_field, ts_low = struct.unpack("!HH", data[:4])
        callno = type_field & 0x7FFF
        ts_ms = self._unwrap_rx_ts(ts_low)

        logger.debug(
            "RX mini frame: callno=%d ts=%d len=%d",
            callno, ts_low, len(data),
        )

        voice_payload = data[4:]
        if voice_payload and self.on_audio_frame:
            asyncio.ensure_future(self.on_audio_frame(voice_payload, ts_ms))

        # ACK the mini frame's destination call number
        self._send_ack(dest_callno=callno, src_callno=self._callno)

    def _on_full_frame(self, data: bytes) -> None:
        """Parse and dispatch a full frame."""
        if len(data) < 12:
            return

        first_word, second_word, ts, oseqno, iseqno, frametype, cs = (
            struct.unpack("!HHIBBBB", data[:12])
        )
        payload = data[12:]

        src_callno = first_word & 0x7FFF
        c = (cs >> 7) & 1
        subclass = cs & 0x7F

        # Dispatch by frame type — sequence tracking per type
        if frametype == IAX_TYPE_IAX:
            # Route sequence tracking through handler (IAX subtypes may
            # use per-callno sequences like qualify POKE/PONG).
            self._on_iax_control(subclass, src_callno, payload, ts=ts,
                                 oseqno=oseqno, c=c)
        elif frametype == IAX_TYPE_CONTROL:
            # Non-IAX frames always use the global sequence
            if c == 0:
                self._iseqno = oseqno
            self._on_control(subclass, src_callno)
        elif frametype == IAX_TYPE_VOICE:
            # Incoming voice full-frame (not mini) — voice audio from Asterisk
            if c == 1:
                pass  # Retransmission or ACK-only, no payload
            else:
                # Full frames carry the 32-bit timestamp that anchors the
                # 16-bit mini frame timeline.
                self._rx_ts32 = ts
                if payload and self.on_audio_frame:
                    logger.debug(
                        "RX full VOICE: ts=%d len=%d", ts, len(payload),
                    )
                    asyncio.ensure_future(self.on_audio_frame(payload, ts))
            # ACK every voice full frame so Asterisk keeps sending audio.
            # Without this, Asterisk retransmits a few times then hangs up.
            # Mirrors the ACK pattern in _on_mini_frame (line 601).
            self._send_ack(dest_callno=src_callno, src_callno=self._callno)

    def _on_iax_control(self, subclass: int, src_callno: int, payload: bytes,
                         ts: int = 0, oseqno: int = 0, c: int = 0) -> None:
        """Handle IAX control frames (registration, call setup).

        ts: received timestamp — MUST be echoed for PING/PONG RTT.
        oseqno / c: received sequence fields — used for per-call tracking.
        """
        # Track incoming sequence number per type
        if c == 0:
            if subclass == 0x1E:  # POKE — own sequence space
                self._poke_iseqno = oseqno
            elif subclass not in (IAX_CMD_PING, IAX_CMD_PONG):
                # PING/PONG also on the POKE call — skip them too
                self._iseqno = oseqno

        if subclass == IAX_CMD_REGACK:
            self._response_data = "REGACK"
            self._response_event.set()

        elif subclass == IAX_CMD_REGREJ:
            self._response_data = "REGREJ"
            self._response_event.set()

        elif subclass == IAX_CMD_CALLTOKEN:
            # Asterisk CallToken challenge — chan_iax2 handle_call_token Case 1.
            # The token is sha1(source address + timestamp + a private Asterisk
            # secret), so it can ONLY be echoed back verbatim; it cannot be
            # recomputed and it is not an MD5 of the password.
            ies = _parse_ies(payload)
            token = ies.get(IE_CALLTOKEN, b"")
            if not token:
                logger.warning("CALLTOKEN challenge carries no token — ignoring")
            elif self._state < self.STATE_CALLING:
                logger.warning(
                    "CALLTOKEN challenge outside call setup — ignoring "
                    "(CallToken for registration is not implemented)"
                )
            else:
                logger.info(
                    "CALLTOKEN challenge (%d bytes) — re-sending NEW with token",
                    len(token),
                )
                # chan_iax2's resend_with_token() resets its sequence numbers
                # and re-sends the identical NEW; mirror that so Asterisk
                # treats this as a fresh dialog rather than a duplicate.
                self._oseqno = 0
                self._send_new(
                    self._called_number,
                    self._caller_number,
                    calltoken=token,
                )
                self._oseqno = (self._oseqno + 1) & 0xFF

        elif subclass == IAX_CMD_ACCEPT:
            if self._ignore_retransmit and self._response_data == "NEWACK":
                # Retransmission of ACCEPT — ignore to avoid waking up
                # the ANSWER wait with stale data
                return
            self._dest_callno = src_callno
            logger.debug("NEWACK received, dest_callno=%d", self._dest_callno)
            self._response_data = "NEWACK"
            self._response_event.set()
            # CRITICAL: ACK the ACCEPT so Asterisk knows we received it.
            # Without this ACK, Asterisk keeps retransmitting ACCEPT and never
            # proceeds to RINGING/ANSWER.
            self._send_ack(dest_callno=self._dest_callno, src_callno=self._callno)

        elif subclass == IAX_CMD_AUTHREQ:
            # Asterisk challenges our NEW frame — auth=md5 requires AUTHREP.
            # Flow: NEW → AUTHREQ(challenge) → AUTHREP(MD5) → ACCEPT
            self._dest_callno = src_callno  # Asterisk's call number for this call
            ies = _parse_ies(payload)

            if IE_CALLTOKEN in ies:
                challenge = ies[IE_CALLTOKEN]
                logger.info(
                    "AUTHREQ with CallToken: %d bytes — sending AUTHREP",
                    len(challenge),
                )
            elif IE_CHALLENGE in ies:
                challenge = ies[IE_CHALLENGE]
                logger.info(
                    "AUTHREQ with IE_CHALLENGE: %d bytes — sending AUTHREP",
                    len(challenge),
                )
            else:
                # Raw challenge (no IE wrapping) — common in chan_iax2
                challenge = payload
                logger.info(
                    "AUTHREQ with raw challenge: %d bytes — sending AUTHREP",
                    len(challenge),
                )

            self._call_auth_challenge = challenge
            self._send_authrep()
            # Do NOT set _response_event — continue waiting for ACCEPT

        elif subclass == IAX_CMD_NEW and self._state >= self.STATE_REGISTERED:
            """Inbound NEW: Asterisk is calling our registered phone."""
            self._inbound_called_num = self._parse_called_number(payload)
            self._dest_callno = src_callno
            self._state = self.STATE_CALLING
            logger.info(
                "Inbound NEW from Asterisk — called=%s peer_callno=%d",
                self._inbound_called_num, src_callno,
            )
            # NEWACK immediately
            ie_called = _make_ie(IE_CALLED_NUMBER, self._inbound_called_num)
            self._send_full_frame(
                dest_callno=self._dest_callno,
                frametype=IAX_TYPE_IAX,
                subclass=IAX_CMD_ACCEPT,
                payload=ie_called,
            )
            # Invoke callback so server.py sends ACCEPT + ANSWER
            if self.on_inbound_call:
                asyncio.ensure_future(self.on_inbound_call(self._inbound_called_num))

        elif subclass == IAX_CMD_HANGUP:
            if not self._is_current_callno(src_callno):
                logger.debug(
                    "Ignoring HANGUP from unrelated callno=%d (expected=%d)",
                    src_callno, self._expected_callno(),
                )
                return
            logger.info("Remote HANGUP received")
            self._state = self.STATE_REGISTERED
            self._dest_callno = 0
            self._inbound_called_num = ""
            self._call_auth_challenge = None  # Clear auth state
            self._response_data = "HANGUP"
            self._response_event.set()
            if self.on_disconnect:
                asyncio.ensure_future(self.on_disconnect())

        elif subclass == IAX_CMD_ACK:
            pass  # Acknowledgement — no action needed

        elif subclass == IAX_CMD_PING:
            self._send_pong(dest_callno=src_callno, src_callno=self._callno, ts=ts)

        elif subclass == 0x1E:  # POKE — Asterisk qualify/keepalive
            logger.debug("POKE from Asterisk (callno=%d) — sending PONG", src_callno)
            self._send_poke_pong(dest_callno=src_callno, ts=ts)

    def _expected_callno(self) -> int:
        """Peer call number expected for frames of the current dialog."""
        if self._state >= self.STATE_CALLING:
            return self._dest_callno
        return self._reg_callno

    def _is_current_callno(self, src_callno: int) -> bool:
        """Reject retransmissions from calls other than the active dialog.

        Asterisk retransmits HANGUP/ANSWER frames from earlier calls. Without
        this check a stale HANGUP arriving in the short ANSWER wait wins the
        race: the client reports the call as failed while Asterisk keeps the
        channel Up and the later ANSWER is logged too late to matter.
        """
        expected = self._expected_callno()
        return expected != 0 and src_callno == expected

    def _on_control(self, subclass: int, src_callno: int) -> None:
        """Handle control frames (ringing, answer) for the current call."""
        if subclass in (CONTROL_RINGING, CONTROL_ANSWER) \
                and not self._is_current_callno(src_callno):
            logger.debug(
                "Ignoring control 0x%02x from unrelated callno=%d (expected=%d)",
                subclass, src_callno, self._expected_callno(),
            )
            return

        if subclass == CONTROL_RINGING:
            logger.debug("Call ringing")
            self._response_data = "RINGING"
            self._response_event.set()

        elif subclass == CONTROL_ANSWER:
            logger.info("Call answered")
            self._dest_callno = src_callno
            self._response_data = "ANSWER"
            self._response_event.set()


# ---------------------------------------------------------------------------
# IAX2Call — represents a single active IAX2 call (server side)
# ---------------------------------------------------------------------------

class IAX2Call:
    """Represents a single IAX2 call on the server side.

    Created when an inbound NEW frame is received. Tracks call state,
    sequence numbers, and provides methods for sending frames back
    to the peer (Asterisk).

    Attributes
    ----------
    callno : int
        Local call number (allocated by IAX2Server).
    peer_callno : int
        Peer's call number (from the NEW frame source callno).
    called_num : str
        Called number from the NEW frame (IE_CALLED_NUMBER).
    state : int
        One of CALL_STATE_* constants.
    last_activity : float
        Monotonic timestamp of last received frame.
    peer_addr : tuple[str, int]
        Peer address (host, port) for sending frames.
    """

    def __init__(
        self,
        callno: int,
        peer_callno: int,
        called_num: str,
        peer_addr: tuple[str, int],
        transport: asyncio.DatagramTransport,
        start_ts: float,
    ) -> None:
        self.callno = callno
        self.peer_callno = peer_callno
        self.called_num = called_num
        self.state = CALL_STATE_CALLING
        self.last_activity: float = time.monotonic()
        self.peer_addr = peer_addr

        # Internal
        self._transport = transport
        self._start_ts = start_ts
        self.oseqno: int = 0
        self.iseqno: int = 0

        # TX media timestamp counter (ms) — advances by payload duration
        # (len//8 for 8 kHz ulaw) instead of the wall clock, so back-to-back
        # buffers in the same millisecond never repeat a ts (Asterisk's
        # jitter buffer drops repeats as duplicate replays). Mirrors
        # IAX2Session._tx_media_ts.
        self._tx_media_ts: int = 0

        # chan_iax2 keeps voiceformat == 0 until a full VOICE frame declares
        # the codec; while it is 0 every mini frame is VNAKed and dropped.
        self._voice_format_sent: bool = False

        # -- Public callbacks (set by server.py) --
        self.on_voice: Optional[Callable[[bytes], Awaitable[None]]] = None
        self.on_hangup: Optional[Callable[["IAX2Call"], Awaitable[None]]] = None
        self.on_accepted: Optional[Callable[["IAX2Call"], Awaitable[None]]] = None

    # -- Frame sending helpers --

    def _send_full_frame(
        self,
        frametype: int,
        subclass: int,
        payload: bytes = b"",
        c: int = 0,
        ts: int | None = None,
    ) -> None:
        """Build and send a full IAX2 frame for this call."""
        if ts is None:
            ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        # F=1 for full frames (Asterisk convention, opposite of RFC 5456)
        first_word = 0x8000 | (self.callno & 0x7FFF)
        second_word = self.peer_callno & 0x7FFF
        cs = ((c & 1) << 7) | (subclass & 0x7F)

        header = struct.pack(
            "!HHIBBBB",
            first_word,
            second_word,
            ts,
            self.oseqno & 0xFF,
            self.iseqno & 0xFF,
            frametype & 0xFF,
            cs & 0xFF,
        )
        log_frametype = {0x06: "IAX", 0x01: "DTMF", 0x02: "VOICE", 0x04: "CONTROL"}.get(frametype & 0xFF, f"0x{frametype:02X}")
        log_subclass = subclass & 0x7F
        c_bit = (subclass >> 7) & 1
        logger.debug("send_full: %s.%s (C=%d) src=%d dst=%d ts=%d oseq=%d iseq=%d hex=%s",
                     log_frametype, log_subclass, c_bit,
                     first_word & 0x7FFF, second_word & 0x7FFF,
                     ts, self.oseqno & 0xFF, self.iseqno & 0xFF,
                     (header + payload).hex())
        self._transport.sendto(header + payload, self.peer_addr)
        self.oseqno = (self.oseqno + 1) & 0xFF

    def _send_ack(self) -> None:
        """Send a standalone ACK frame (C=0, subclass=ACK).

        Uses C=0 because Asterisk's chan_iax2 marks C=1 IAX frames as
        ``Subclass: Unknown`` and immediately hangs up.

        An ACK does NOT consume an oseqno: ``send_command_immediate`` builds
        it with the current sequence and chan_iax2 never counts ACK/INVAL/
        VNAK/TX* frames towards its expected iseqno. Advancing here made
        every later full frame (notably the DTMF that keys PTT) arrive one
        ahead of what Asterisk expected, so it answered with VNAK and
        dropped it: Keyups never moved on ``rpt stats``.
        """
        ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        first_word = 0x8000 | (self.callno & 0x7FFF)  # F=1 | src callno
        second_word = self.peer_callno & 0x7FFF
        cs = IAX_CMD_ACK & 0x7F  # C=0 | subclass=ACK
        ack = struct.pack(
            "!HHIBBBB",
            first_word, second_word, ts,
            self.oseqno & 0xFF,             # unchanged: an ACK consumes no slot
            self.iseqno & 0xFF,             # next expected from the peer
            IAX_TYPE_IAX, cs,
        )
        logger.debug("ACK sent to %s:%d callno=%d peer_callno=%d oseq=%d iseq=%d",
                     self.peer_addr[0], self.peer_addr[1],
                     self.callno, self.peer_callno,
                     self.oseqno & 0xFF, self.iseqno & 0xFF)
        self._transport.sendto(ack, self.peer_addr)


    def send_newack(self) -> None:
        """Send ACCEPT acknowledging an incoming NEW frame.

        Delegates to send_accept which includes both IE_CALLED_NUMBER and
        IE_FORMAT.  Kept as a separate method for API clarity but no longer
        duplicates the payload logic.
        """
        self.send_accept()

    def send_accept(self) -> None:
        """Send ACCEPT frame (subclass 0x07 per RFC 5456) — accept the incoming call.

        Includes IE_CALLED_NUMBER (echo) and IE_FORMAT (confirm ULAW).
        Asterisk requires format confirmation or it ignores ACCEPT.
        """
        payload = (
            _make_ie(IE_CALLED_NUMBER, self.called_num)
            + _make_ie(IE_FORMAT, struct.pack("!I", CODEC_ULAW))
        )
        self._send_full_frame(IAX_TYPE_IAX, IAX_CMD_ACCEPT, payload=payload)
        logger.debug("ACCEPT sent for callno=%d", self.callno)

    def send_answer(self) -> None:
        """Send ANSWER control frame — mark the call as answered/active."""
        self._send_full_frame(IAX_TYPE_CONTROL, CONTROL_ANSWER)
        self.state = CALL_STATE_ACTIVE
        logger.info("ANSWER sent for callno=%d -> STATE_ACTIVE", self.callno)

    def send_hangup(self) -> None:
        """Send HANGUP frame to terminate the call."""
        if self.state == CALL_STATE_HUNGUP:
            return
        payload = _make_ie(IE_CAUSE, struct.pack("!B", 16))
        self._send_full_frame(IAX_TYPE_IAX, IAX_CMD_HANGUP, payload=payload)
        self.state = CALL_STATE_HUNGUP
        logger.info("HANGUP sent for callno=%d", self.callno)

    def send_dtmf(self, digit: str) -> bool:
        """Send a single DTMF digit via full frame.

        *digit* must be one of ``0-9*A-D#``.
        Returns True if queued, False if call not active.
        """
        if self.state != CALL_STATE_ACTIVE:
            logger.warning("Cannot send DTMF: call not active (state=%d)", self.state)
            return False

        d = DTMF_DIGITS.get(digit)
        if d is None:
            logger.warning("Invalid DTMF digit: %r", digit)
            return False

        self._send_full_frame(IAX_TYPE_DTMF, d)
        logger.debug("DTMF sent: %s", digit)
        return True

    def send_dtmf_string(self, digits: str) -> None:
        """Send a string of DTMF digits sequentially (fire-and-forget)."""
        for d in digits:
            self.send_dtmf(d)

    def _next_tx_media_ts(self, payload_ms: int) -> int:
        """Return the media timestamp for the next outgoing voice frame.

        Mirrors ``IAX2Session._next_tx_media_ts``: step by the payload
        duration so back-to-back buffers never share a timestamp, and snap
        forward after a PTT silence gap so the frame does not land seconds
        behind Asterisk's clock and get dropped by its jitter buffer.
        """
        now_ms = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        step = max(1, payload_ms)
        delta = (now_ms - self._tx_media_ts) & 0xFFFFFFFF
        if delta >= 0x80000000:
            delta -= 0x100000000
        if delta > step:
            self._tx_media_ts = now_ms
        else:
            self._tx_media_ts = (self._tx_media_ts + step) & 0xFFFFFFFF
        return self._tx_media_ts

    def send_voice(self, ulaw_payload: bytes) -> None:
        """Send ulaw audio as an IAX2 voice frame to the peer.

        The first frame of the call must be a full VOICE frame carrying the
        codec bitfield: chan_iax2 keeps ``voiceformat == 0`` until it sees
        one, and while it is 0 every mini frame hits
        ``ast_debug(1, "Received mini frame before first full voice frame")``
        followed by ``iax2_vnak()``. That is the VNAK storm that swallowed
        the bridge's TX audio. The full frame carries this first chunk too.
        """
        if self.state == CALL_STATE_HUNGUP:
            return

        if not self._voice_format_sent:
            self._voice_format_sent = True
            frame_ts = self._next_tx_media_ts(len(ulaw_payload) // 8)
            self._send_full_frame(
                IAX_TYPE_VOICE,
                CODEC_ULAW,  # AST_FORMAT_ULAW = 1ULL << 2
                payload=ulaw_payload,
                ts=frame_ts,
            )
            return

        ts_low = self._next_tx_media_ts(len(ulaw_payload) // 8) & 0xFFFF

        # Mini frame (RFC 5456 §8.1.2): F=0 and the SOURCE call number
        # (chan_iax2: ``mh->callno = htons(fr->callno)`` with no flag).
        type_field = self.callno & 0x7FFF
        mini = struct.pack("!HH", type_field, ts_low)
        self._transport.sendto(mini + ulaw_payload, self.peer_addr)

    def send_ack(self) -> None:
        """Send ACK frame (C=1) for this call."""
        self._send_full_frame(IAX_TYPE_IAX, IAX_CMD_ACK, c=1)

    def handle_frame(
        self,
        frametype: int,
        subclass: int,
        c: int,
        payload: bytes,
        ts: int | None = None,
    ) -> None:
        """Dispatch an incoming full frame to this call.

        Called by IAX2Server when a frame matches this call.
        After dispatch, sends a standalone ACK (C=1) for non-IAX frames
        that aren't themselves ACKs, so Asterisk knows we received them
        and doesn't retransmit.
        """
        self.last_activity = time.monotonic()

        if c == 0:
            # Update input sequence tracking
            pass  # caller already updated iseqno

        maybe_ack = True  # set False for frames that handle their own response

        if frametype == IAX_TYPE_IAX:
            maybe_ack = False  # _handle_iax handles its own ACK/response
            self._handle_iax(subclass, payload, ts=ts)
        elif frametype == IAX_TYPE_CONTROL:
            self._handle_control(subclass)
        elif frametype == IAX_TYPE_VOICE and c == 0 and payload and self.on_voice:
            logger.debug("VOICE payload: %d bytes", len(payload))
            asyncio.ensure_future(self.on_voice(payload))
        elif frametype == IAX_TYPE_DTMF:
            logger.debug("DTMF received from peer: 0x%02X", subclass)
            # DTMF from Asterisk → forward to WS (future use)
        else:
            logger.debug("Unhandled frame type=0x%02X sub=0x%02X c=%d", frametype, subclass, c)

        # Send standalone ACK for C=0 frames that advanced iseqno and weren't
        # already responded to.  Without this, Asterisk retransmits and
        # eventually drops the call.
        if c == 0 and maybe_ack:
            self._send_ack()

    def _handle_iax(self, subclass: int, payload: bytes, ts: int | None = None) -> None:
        """Handle IAX control frames for this call."""
        if subclass == IAX_CMD_HANGUP:
            logger.info("Remote HANGUP for callno=%d", self.callno)
            self.state = CALL_STATE_HUNGUP
            if self.on_hangup:
                asyncio.ensure_future(self.on_hangup(self))
        elif subclass == IAX_CMD_ACK:
            pass  # No action needed
        elif subclass == IAX_CMD_PING:
            # PONG in our call context, echoing the peer's ts so it can
            # compute RTT; its iseqno is what ACKs the PING.
            self._send_full_frame(IAX_TYPE_IAX, IAX_CMD_PONG, ts=ts)
        elif subclass == IAX_CMD_LAGRQ:
            # LAGRP with same timestamp preserves timing for RTT measurement
            self._send_full_frame(IAX_TYPE_IAX, IAX_CMD_LAGRP, ts=ts)
        elif subclass == IAX_CMD_PONG:
            pass  # Ignore PONG — we didn't send PING
        elif subclass == IAX_CMD_VNAK:
            # Asterisk rejected a frame as out of order and wants it
            # retransmitted. We keep no retransmission queue, so log it:
            # a healthy link must not produce these.
            logger.warning(
                "VNAK for callno=%d — peer rejected a frame (expecting oseq=%d)",
                self.callno, self.iseqno,
            )
        elif subclass == IAX_CMD_TXACC:
            # TXACC (0x14) acknowledges our ACCEPT — call is established.
            logger.info("TXACC received for callno=%d — call established", self.callno)
            self._send_ack()
            if self.state != CALL_STATE_ACTIVE:
                self.state = CALL_STATE_ACTIVE
                if self.on_accepted:
                    asyncio.ensure_future(self.on_accepted(self))
        else:
            logger.debug("Unhandled IAX frame: subclass=0x%02X", subclass)

    def _handle_control(self, subclass: int) -> None:
        """Handle control frames (e.g. ANSWER from Asterisk)."""
        if subclass == CONTROL_ANSWER:
            logger.info("CONTROL_ANSWER received for callno=%d", self.callno)
            if self.state != CALL_STATE_ACTIVE:
                self.state = CALL_STATE_ACTIVE
                # CONTROL_ANSWER is the real establishment signal for a
                # normal call (TXACC only belongs to attended transfers).
                if self.on_accepted:
                    asyncio.ensure_future(self.on_accepted(self))


# ---------------------------------------------------------------------------
# IAX2Server — UDP listener for inbound IAX2 calls
# ---------------------------------------------------------------------------

class _ServerProtocol(asyncio.DatagramProtocol):
    """Internal protocol class for IAX2Server's datagram endpoint."""

    def __init__(self, server: IAX2Server) -> None:
        self._server = server

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._server._on_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        logger.error("IAX2 server transport error: %s", exc)


class IAX2Server:
    """IAX2 server — listens for inbound NEW frames from Asterisk.

    Manages the UDP listener on port 9092, allocates call numbers
    for incoming calls, dispatches keepalive frames (PING→PONG,
    LAGRQ→LAGRP) at the transport level, and routes call-specific
    frames to the appropriate IAX2Call instance.

    Also handles IAX2 registration so Asterisk learns the server's
    address (127.0.0.1:9092) for incoming call routing.

    Usage
    -----
        server = IAX2Server()
        server.on_new_call = my_on_new_call_callback
        await server.start("0.0.0.0", 9092)
        await server.register("webrtc-bridge", "secret", "127.0.0.1", 4569)
        ...
        await server.unregister("127.0.0.1", 4569)
        await server.stop()
    """

    def __init__(self) -> None:
        self._transport: Optional[asyncio.DatagramTransport] = None
        self._calls: dict[int, IAX2Call] = {}   # local callno → IAX2Call
        self._next_callno: int = 0x0001
        self._start_ts: float = 0.0

        # Registration state
        self._registered: bool = False
        self._reg_callno: int = REG_CALLNO & 0x7FFF
        self._reg_response_event: Optional[asyncio.Event] = None
        self._reg_response_data: Optional[str] = None
        self._reg_calltoken: Optional[bytes] = None  # CallToken from REGAUTH

        # Registration params (stored for REGAUTH retry)
        self._reg_username: str = ""
        self._reg_password: str = ""
        self._reg_host: str = "127.0.0.1"
        self._reg_port: int = 4569

        # -- Public callback --
        self.on_new_call: Optional[Callable[[IAX2Call], Awaitable[None]]] = None

    @property
    def is_running(self) -> bool:
        return self._transport is not None

    @property
    def is_registered(self) -> bool:
        return self._registered

    async def start(self, host: str = "0.0.0.0", port: int = 9092) -> None:
        """Start the UDP listener on *host*:*port*."""
        if self._transport is not None:
            logger.warning("IAX2 server already running")
            return

        loop = asyncio.get_running_loop()
        self._start_ts = time.monotonic()

        try:
            self._transport, _ = await loop.create_datagram_endpoint(
                lambda: _ServerProtocol(self),
                local_addr=(host, port),
            )
            logger.info("IAX2 server listening on %s:%d", host, port)
        except OSError as exc:
            raise ConnectionError(
                f"Cannot bind IAX2 server to {host}:{port}: {exc}"
            ) from exc

    async def stop(self) -> None:
        """Stop the UDP listener and tear down all active calls."""
        if self._transport is None:
            return

        # Hang up all active calls
        for callno, call in list(self._calls.items()):
            try:
                call.send_hangup()
            except Exception:
                pass
        self._calls.clear()

        self._transport.close()
        self._transport = None
        logger.info("IAX2 server stopped")

    # -- Registration --

    async def register(
        self,
        username: str,
        password: str,
        host: str = "127.0.0.1",
        port: int = 4569,
        timeout: float = REG_TIMEOUT,
    ) -> bool:
        """Register with Asterisk so it knows our address for incoming calls.

        Sends REGREQ from the server socket (port 9092) so Asterisk learns
        the bridge's address.  Returns True on success.
        Raises PermissionError on REGREJ, TimeoutError on timeout.

        Supports ASL3 CallToken challenge-response:
        1. Send REGREQ (username + calltoken IE if available)
        2. Receive REGAUTH(0x28) with CallToken challenge
        3. Compute MD5(CallToken + password)
        4. Send REGREQ with CallToken IE + MD5 response (no plaintext password)
        """
        if self._registered:
            return True
        if self._transport is None:
            raise RuntimeError("IAX2 server not started — cannot register")

        # Store params for REGAUTH retry
        self._reg_username = username
        self._reg_password = password
        self._reg_host = host
        self._reg_port = port
        self._reg_calltoken = None

        self._reg_response_event = asyncio.Event()
        retries = 0

        while retries < MAX_REG_RETRIES:
            self._reg_response_event.clear()
            self._reg_response_data = None

            if self._reg_calltoken is not None:
                # REGAUTH received — send MD5 challenge-response
                logger.info("Sending REGREQ with CallToken + MD5 response")
                self._send_regreq_with_calltoken()
            else:
                # Initial REGREQ (with calltoken IE if we have one cached)
                self._send_regreq(username, password, (host, port))

            try:
                await asyncio.wait_for(
                    self._reg_response_event.wait(), timeout=timeout
                )
            except asyncio.TimeoutError:
                retries += 1
                logger.warning(
                    "REGREQ timeout (%d/%d)", retries, MAX_REG_RETRIES
                )
                continue

            if self._reg_response_data == "REGACK":
                self._registered = True
                logger.info(
                    "IAX2 registered as '%s' (server mode) -> %s:%d",
                    username, host, port,
                )
                return True

            if self._reg_response_data == "REGREJ":
                self._registered = False
                self._reg_calltoken = None
                raise PermissionError(
                    "IAX2 registration rejected by Asterisk"
                )

            # REGAUTH — CallToken challenge received
            if self._reg_response_data == "REGAUTH":
                # CallToken is stored by _on_registration_response
                if self._reg_calltoken is not None:
                    logger.info(
                        "REGAUTH challenge received — CallToken=%d bytes, "
                        "will send MD5 response next",
                        len(self._reg_calltoken),
                    )
                    retries += 1
                    continue
                else:
                    logger.warning(
                        "REGAUTH received but no CallToken extracted"
                    )
                    retries += 1
                    continue

        raise TimeoutError("IAX2 registration failed after all retries")

    async def unregister(
        self,
        host: str = "127.0.0.1",
        port: int = 4569,
    ) -> None:
        """Send REGREL to release the registration."""
        if not self._registered:
            return
        self._send_regrel((host, port))
        self._registered = False
        logger.info("IAX2 unregistered (server mode)")

    def _send_regreq(
        self,
        username: str,
        password: str,
        addr: tuple[str, int],
    ) -> None:
        """Send REGREQ from the server socket.

        Includes an empty CallToken IE to signal CallToken support.
        With calltokenoptional=127.0.0.1 in iax.conf, Asterisk should
        accept this without requiring a full challenge-response.
        """
        payload = (
            _make_ie(IE_USERNAME, username)
            + _make_ie(IE_PASSWORD, password)
            + _make_ie(IE_CALLTOKEN, b"")  # Empty CallToken signals support
        )
        ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        first_word = 0x8000 | (self._reg_callno & 0x7FFF)  # F=1 | src callno
        second_word = 0
        cs = IAX_CMD_REGREQ & 0x7F

        header = struct.pack(
            "!HHIBBBB",
            first_word, second_word, ts, 0, 0,
            IAX_TYPE_IAX, cs,
        )
        if self._transport:
            self._transport.sendto(header + payload, addr)
        logger.debug(
            "REGREQ sent to %s:%d as '%s' payload_hex=%s frame_hex=%s",
            *addr, username, payload.hex(), (header + payload).hex(),
        )

    def _send_regrel(self, addr: tuple[str, int]) -> None:
        """Send REGREL from the server socket."""
        ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        first_word = 0x8000 | (self._reg_callno & 0x7FFF)  # F=1 | src callno
        second_word = 0
        cs = IAX_CMD_REGREL & 0x7F

        header = struct.pack(
            "!HHIBBBB",
            first_word, second_word, ts, 0, 0,
            IAX_TYPE_IAX, cs,
        )
        if self._transport:
            self._transport.sendto(header, addr)
        logger.debug("REGREL sent to %s:%d", *addr)

    def _send_regreq_with_calltoken(self) -> None:
        """Send REGREQ with CallToken + MD5(challenge + password).

        Called after receiving REGREJ/REGAUTH with CallToken IE.
        Per chan_iax2 CallToken auth flow:
          - IE_USERNAME
          - IE_CALLTOKEN (echo back the challenge)
          - IE_MD5_RESULT = MD5(CallToken_bytes + password)

        NO plaintext IE_PASSWORD — the MD5 replaces it.
        """
        if self._reg_calltoken is None:
            logger.error("_send_regreq_with_calltoken: no CallToken stored")
            return

        # MD5(CallToken_bytes + password). Asterisk compares this against a
        # 32-char hex string (register_verify: sprintf "%02hhx"), so send the
        # hex form — never the raw 16-byte digest.
        md5_input = self._reg_calltoken + self._reg_password.encode("utf-8")
        md5_hash = hashlib.md5(md5_input).hexdigest()

        payload = (
            _make_ie(IE_USERNAME, self._reg_username)
            + _make_ie(IE_CALLTOKEN, self._reg_calltoken)
            + _make_ie(IE_MD5_RESULT, md5_hash)
        )
        ts = int((time.monotonic() - self._start_ts) * 1000) & 0xFFFFFFFF
        first_word = 0x8000 | (self._reg_callno & 0x7FFF)  # F=1 | src callno
        second_word = 0
        cs = IAX_CMD_REGREQ & 0x7F

        header = struct.pack(
            "!HHIBBBB",
            first_word, second_word, ts, 0, 0,
            IAX_TYPE_IAX, cs,
        )
        addr = (self._reg_host, self._reg_port)
        if self._transport:
            self._transport.sendto(header + payload, addr)
        logger.debug(
            "REGREQ (CallToken+MD5) sent to %s:%d calltoken_hex=%s md5_hex=%s",
            *addr, self._reg_calltoken.hex(), md5_hash.hex(),
        )

    def _on_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        """Parse an incoming datagram and dispatch."""
        if len(data) < 4:
            return

        type_field = struct.unpack("!H", data[:2])[0]
        f = (type_field >> 15) & 1

        logger.debug("DG: %dB from %s:%d first=0x%04X f=%d", len(data), *addr, type_field, f)

        if f:
            self._on_full_frame(data, addr)     # F=1 → Full frame (Asterisk convention)
        else:
            self._on_mini_frame(data, addr)      # F=0 → Mini frame

    def _on_mini_frame(self, data: bytes, addr: tuple[str, int]) -> None:
        """Handle incoming mini (or misclassified full) voice frame."""
        if len(data) < 4:
            return

        type_field = struct.unpack("!H", data[:2])[0]
        dest_callno = type_field & 0x7FFF

        # V2 mini frame detection: first byte 0x00 + F=0 → extended format
        # V2 header: [00 | SCallno(24bit) | Timestamp(32bit)]
        if data[0] == 0 and len(data) >= 8:
            sc = (data[1] << 16) | (data[2] << 8) | data[3]
            ts_v2 = struct.unpack("!I", data[4:8])[0]
            call = self._find_call_by_peer(sc)
            voice_payload = data[8:]
            if call is not None and voice_payload and call.on_voice:
                call.last_activity = time.monotonic()
                asyncio.ensure_future(call.on_voice(voice_payload))
                return
            if call is None:
                logger.debug("V2 mini frame for unknown peer_callno=%d", sc)
                # fall through to full-frame parse attempt below
        else:
            # Classic 4-byte mini frame: [DCallno | Timestamp16]
            # NOTE: AllStar Asterisk places its OWN callno in the DCallno
            # field (not the bridge's), so we must search by peer_callno too.
            _ts_low = struct.unpack("!H", data[2:4])[0]
            call = self._find_call(dest_callno)
            if call is None:
                call = self._find_call_by_peer(dest_callno)
            if call is not None:
                call.last_activity = time.monotonic()
                voice_payload = data[4:]
                if voice_payload and call.on_voice:
                    asyncio.ensure_future(call.on_voice(voice_payload))
                return

        # Fallback: if call not found and data looks like a full frame
        if len(data) >= 12:
            logger.debug(
                "Mini frame has no call for callno=%d — trying full-frame parse",
                dest_callno,
            )
            self._on_full_frame(data, addr)
            return

        logger.debug("Mini frame for unknown callno=%d", dest_callno)

    def _on_full_frame(self, data: bytes, addr: tuple[str, int]) -> None:
        """Parse and dispatch a full frame."""
        if len(data) < 12:
            return

        first_word, second_word, ts, oseqno, iseqno, frametype, cs = (
            struct.unpack("!HHIBBBB", data[:12])
        )
        payload = data[12:]

        src_callno = first_word & 0x7FFF
        dest_callno = second_word & 0x7FFF
        c = (cs >> 7) & 1
        subclass = cs & 0x7F

        # --- Registration responses (dest_callno == 0, from Asterisk) ---
        if dest_callno == 0 and frametype == IAX_TYPE_IAX and subclass in (
            IAX_CMD_REGACK, IAX_CMD_REGREJ, IAX_CMD_REGAUTH, 0x28,
        ):
            self._on_registration_response(subclass, src_callno, payload)
            return

        # --- NEW frame (dest_callno == 0, subclass == NEW) ---
        if dest_callno == 0 and frametype == IAX_TYPE_IAX and subclass == IAX_CMD_NEW:
            self._on_new(data, addr, src_callno, ts, oseqno)
            return

        # --- Keepalive at transport level (no call context needed) ---
        if frametype == IAX_TYPE_IAX:
            logger.debug("IAX frame from %s:%d sub=0x%02X c=%d src=%d dst=%d ts=%d",
                         *addr, subclass, c, src_callno, dest_callno, ts)
            # An in-call PING/LAGRQ consumes one of the peer's oseqno and is
            # retransmitted until our reply carries both call numbers. Replying
            # from callno 0 left it un-ACKed: chan_iax2 logged "Max retries
            # exceeded" and dropped the call ~40 s after it was placed, with no
            # HANGUP, so the bridge kept keying a dead call. Those go through
            # the per-call dispatch below.
            in_call = dest_callno in self._calls
            if subclass == IAX_CMD_PING and not in_call:
                logger.debug("PING from %s:%d — echoing ts=%d", *addr, ts)
                self._send_pong(dest_callno=first_word, src_callno=0, ts=ts, addr=addr)
                logger.debug("PONG sent to %s:%d", *addr)
                return
            if subclass == IAX_CMD_LAGRQ and not in_call:
                self._send_lagrp(dest_callno=first_word, src_callno=0, ts=ts, addr=addr)
                return
            # POKE (0x1E) — Asterisk qualify/keepalive for out-of-call peers
            if subclass == 0x1E:
                logger.debug("POKE from %s:%d — echoing ts=%d  hex=%s",
                             *addr, ts, data[:16].hex())
                # The PONG needs a non-zero source callno: chan_iax2 cannot
                # match a reply from callno 0 to its POKE, so ``qualify=yes``
                # marked the bridge UNREACHABLE within a minute and refused
                # every later Originate — the phone connected but never got a
                # call to transmit on.
                self._send_pong(
                    dest_callno=first_word, src_callno=POKE_CALLNO,
                    ts=ts, addr=addr, iseqno=(oseqno + 1) & 0xFF,
                )
                logger.debug("PONG sent to %s:%d (POKE reply)", *addr)
                return

        # --- Dispatch to active call ---
        call = self._find_call(dest_callno, src_callno)
        if call is None:
            logger.debug(
                "Frame for unknown call: type=0x%02X sub=0x%02X src=%d dst=%d",
                frametype, subclass, src_callno, dest_callno,
            )
            return

        call.last_activity = time.monotonic()

        # Sequence number tracking. chan_iax2 never counts ACK/INVAL/VNAK/
        # TXCNT/TXACC towards the expected receive sequence, and neither do
        # we (same list, same reason).
        seq_exempt = (
            frametype == IAX_TYPE_IAX
            and subclass in NO_SEQ_ADVANCE_SUBCLASSES
        )
        seq_advanced = False
        if not seq_exempt:
            if oseqno == call.iseqno:
                call.iseqno = (call.iseqno + 1) & 0xFF
                seq_advanced = True
            else:
                # Out of order. A duplicate (already seen) is re-ACKed so the
                # peer stops retransmitting; a forward gap is left alone
                # because Asterisk retransmits un-ACKed full frames and we
                # never send VNAK. Either way it must not be dispatched:
                # processing it would apply an ANSWER/DTMF twice.
                if ((call.iseqno - oseqno) & 0xFF) < 128:
                    call._send_ack()
                logger.debug(
                    "RX out of order: type=0x%02X sub=0x%02X expecting oseq=%d "
                    "got %d — frame ignored",
                    frametype, subclass, call.iseqno, oseqno,
                )
                return
        logger.debug(
            "RX frame: type=0x%02X sub=0x%02X c=%d oseq=%d iseq=%d "
            "src=%d dst=%d seq_advanced=%s exempt=%s",
            frametype, subclass, c, oseqno, call.iseqno,
            src_callno, dest_callno, seq_advanced, seq_exempt,
        )
        call.handle_frame(frametype, subclass, c, payload, ts=ts)

    def _on_registration_response(
        self, subclass: int, src_callno: int, payload: bytes
    ) -> None:
        """Handle REGACK/REGREJ/REGAUTH/0x28 from Asterisk."""
        if subclass == IAX_CMD_REGACK:
            logger.info("REGACK received — IAX2 registration successful")
            self._reg_response_data = "REGACK"
        elif subclass == IAX_CMD_REGREJ:
            # ASL3 sends REGREJ with CallToken IE when calltoken is required.
            # This is NOT a hard failure — it's a challenge-response prompt.
            ies = _parse_ies(payload)
            if IE_CALLTOKEN in ies:
                self._reg_calltoken = ies[IE_CALLTOKEN]
                logger.info(
                    "REGREJ with CallToken challenge: token=%d bytes hex=%s, "
                    "cause_text=%s",
                    len(self._reg_calltoken),
                    self._reg_calltoken.hex(),
                    ies.get(0x16, b"").decode(errors="replace"),
                )
                self._reg_response_data = "REGAUTH"
            else:
                logger.warning(
                    "REGREJ received (no CallToken) — IAX2 registration rejected "
                    "payload_hex=%s",
                    payload.hex(),
                )
                self._reg_response_data = "REGREJ"
        elif subclass == IAX_CMD_REGAUTH:
            logger.info("REGAUTH received (standard) — auth challenge payload_hex=%s", payload.hex())
            # Extract CallToken IE from REGAUTH payload
            ies = _parse_ies(payload)
            if IE_CALLTOKEN in ies:
                self._reg_calltoken = ies[IE_CALLTOKEN]
                logger.info(
                    "CallToken extracted: %d bytes hex=%s",
                    len(self._reg_calltoken), self._reg_calltoken.hex(),
                )
            self._reg_response_data = "REGAUTH"
        elif subclass == 0x28:
            logger.info("CallToken challenge (0x28) received payload_hex=%s", payload.hex())
            # Extract CallToken IE from 0x28 payload
            ies = _parse_ies(payload)
            if IE_CALLTOKEN in ies:
                self._reg_calltoken = ies[IE_CALLTOKEN]
                logger.info(
                    "CallToken extracted from 0x28: %d bytes hex=%s",
                    len(self._reg_calltoken), self._reg_calltoken.hex(),
                )
            self._reg_response_data = "REGAUTH"

        if self._reg_response_event:
            self._reg_response_event.set()

    def _on_new(self, data: bytes, addr: tuple[str, int],
                src_callno: int, ts: int, oseqno: int) -> None:
        """Handle an incoming NEW frame — allocate callno, create IAX2Call.

        Parses IE_CALLED_NUMBER from the payload, allocates a local call
        number, creates an IAX2Call, and invokes the ``on_new_call``
        callback. The caller is expected to send NEWACK + ACCEPT + ANSWER
        (in ``on_new_call``) to complete setup.
        """
        payload = data[12:]
        logger.debug("NEW frame payload hex=%s len=%d", payload.hex(), len(payload))

        # Parse IEs to extract called number
        called_num = ""
        offset = 0
        while offset < len(payload):
            if offset + 2 > len(payload):
                break
            ie_type = payload[offset]
            ie_len = payload[offset + 1]
            if offset + 2 + ie_len > len(payload):
                break
            ie_value = payload[offset + 2: offset + 2 + ie_len]
            if ie_type == IE_CALLED_NUMBER:
                called_num = ie_value.decode("utf-8", errors="replace")
            offset += 2 + ie_len

        callno = self._allocate_callno()
        if callno is None:
            logger.error("No available call numbers — dropping NEW from %s", addr)
            return

        call = IAX2Call(
            callno=callno,
            peer_callno=src_callno,
            called_num=called_num,
            peer_addr=addr,
            transport=self._transport,
            start_ts=self._start_ts,
        )
        # The NEW consumed the peer's oseqno, so our next expected frame is
        # oseqno + 1. Leaving it at oseqno makes the ACCEPT carry a stale
        # iseqno, so Asterisk never cancels the retransmission and keeps
        # re-sending the NEW.
        call.iseqno = (oseqno + 1) & 0xFF
        self._calls[callno] = call
        logger.info(
            "NEW callno=%d peer_callno=%d called='%s' from %s:%d",
            callno, src_callno, called_num, addr[0], addr[1],
        )

        # Send NEWACK immediately
        call.send_newack()

        # Invoke callback (server.py will send ACCEPT + ANSWER and set _active_call)
        if self.on_new_call:
            asyncio.ensure_future(self.on_new_call(call))

    def _allocate_callno(self) -> int | None:
        """Allocate a unique local call number."""
        start = self._next_callno
        while True:
            candidate = self._next_callno
            self._next_callno = (self._next_callno + 1) & 0x7FFF
            if self._next_callno == 0:
                self._next_callno = 1
            if candidate not in self._calls:
                return candidate
            if self._next_callno == start:
                return None  # All call numbers exhausted

    def _find_call(self, dest_callno: int, src_callno: int = 0) -> IAX2Call | None:
        """Find a call by local callno, falling back to peer callno."""
        if dest_callno in self._calls:
            return self._calls[dest_callno]
        if src_callno in self._calls:
            return self._calls[src_callno]
        # Fallback: search by peer_callno
        for call in self._calls.values():
            if call.peer_callno == src_callno:
                return call
        return None

    def _find_call_by_peer(self, peer_callno: int) -> IAX2Call | None:
        """Find a call by the peer's call number (Asterisk-side)."""
        for call in self._calls.values():
            if call.peer_callno == peer_callno:
                return call
        return None

    def _send_pong(self, dest_callno: int, src_callno: int,
                   ts: int, addr: tuple[str, int], iseqno: int = 0) -> None:
        """Send PONG echoing the PING's timestamp for RTT measurement."""
        # Per RFC 5456 §8.3, PONG MUST echo the received timestamp so
        # Asterisk can calculate round-trip time.  Generating a fresh
        # timestamp causes bogus RTT → Asterisk marks peer UNREACHABLE.
        # first_word: F=1 for full frames (Asterisk convention).
        first_word = 0x8000 | (src_callno & 0x7FFF)
        # second_word: R=0 (not a retransmission) + dest call number.
        # src_callno may have F=1 from Asterisk — mask to 15 bits.
        second_word = dest_callno & 0x7FFF
        cs = IAX_CMD_PONG & 0x7F

        try:
            header = struct.pack(
                "!HHIBBBB",
                first_word, second_word, ts, 0, iseqno & 0xFF,
                IAX_TYPE_IAX, cs,
            )
            if self._transport is None:
                logger.error("_send_pong FAIL: _transport is None")
                return
            logger.debug("_send_pong: sending to %s:%d (first=0x%04X second=0x%04X ts=%d hex=%s)",
                         *addr, first_word, second_word, ts, header.hex())
            self._transport.sendto(header, addr)
        except Exception as exc:
            logger.error("_send_pong FAIL: %s", exc)

    def _send_lagrp(self, dest_callno: int, src_callno: int,
                    ts: int, addr: tuple[str, int]) -> None:
        """Send LAGRP echoing the LAGRQ's timestamp for RTT measurement."""
        # Same RTT echo rule as PONG: the response timestamp MUST match
        # the received timestamp so Asterisk can compute latency.
        first_word = 0x8000 | (src_callno & 0x7FFF)
        second_word = dest_callno & 0x7FFF
        cs = IAX_CMD_LAGRP & 0x7F

        header = struct.pack(
            "!HHIBBBB",
            first_word, second_word, ts, 0, 0,
            IAX_TYPE_IAX, cs,
        )
        self._transport.sendto(header, addr)
