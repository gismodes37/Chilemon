"""The bridge must stay reachable for Asterisk, or the phone never transmits.

chan_iax2 needs a reply it can match to its own frame:

- qualify POKE: a PONG from callno 0 is not matched, the peer turns
  UNREACHABLE and every AMI Originate is refused.
- in-call PING/LAGRQ: a reply outside the call never ACKs the request, so
  Asterisk hits "Max retries exceeded" and drops the call ~40 s in, silently.

Run with: python -m pytest tests/companion/bridge_keepalive_test.py -q
"""

from __future__ import annotations

import asyncio
import struct
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.Services.WebRTCBridge import iax2
from app.Services.WebRTCBridge.ami_client import AMIClient

ADDR = ("127.0.0.1", 4569)
ASTERISK_CALLNO = 5342
SERVER = Path(__file__).resolve().parents[2] / "app/Services/WebRTCBridge/server.py"


def _frame(subclass: int, dest: int, ts: int, oseq: int) -> bytes:
    return struct.pack(
        "!HHIBBBB", 0x8000 | ASTERISK_CALLNO, dest, ts, oseq, 0,
        iax2.IAX_TYPE_IAX, subclass,
    )


def _reply(transport: MagicMock) -> dict[str, int]:
    transport.sendto.assert_called_once()
    src, dst, ts, oseq, iseq, _type, sub = struct.unpack(
        "!HHIBBBB", transport.sendto.call_args.args[0][:12]
    )
    return {"src": src & 0x7FFF, "dst": dst, "ts": ts, "oseq": oseq, "iseq": iseq, "sub": sub}


def _server() -> tuple[iax2.IAX2Server, MagicMock]:
    server = iax2.IAX2Server()
    server._transport = MagicMock()
    return server, server._transport


def test_poke_reply_has_a_source_callno_and_acks_the_poke() -> None:
    server, transport = _server()
    server._on_datagram(_frame(0x1E, 0, 19, 0), ADDR)

    reply = _reply(transport)
    assert reply["sub"] == iax2.IAX_CMD_PONG
    assert reply["src"] == iax2.POKE_CALLNO
    assert reply["dst"] == ASTERISK_CALLNO
    assert reply["ts"] == 19
    assert reply["iseq"] == 1


@pytest.mark.parametrize(
    ("request_cmd", "reply_cmd"),
    [
        (iax2.IAX_CMD_PING, iax2.IAX_CMD_PONG),
        (iax2.IAX_CMD_LAGRQ, iax2.IAX_CMD_LAGRP),
    ],
)
def test_in_call_keepalive_is_answered_inside_the_call(request_cmd: int, reply_cmd: int) -> None:
    server, transport = _server()
    call = iax2.IAX2Call(
        callno=7, peer_callno=ASTERISK_CALLNO, called_num="1000",
        peer_addr=ADDR, transport=transport, start_ts=0.0,
    )
    call.iseqno, call.oseqno = 3, 2
    server._calls[7] = call

    server._on_datagram(_frame(request_cmd, 7, 10016, 3), ADDR)

    reply = _reply(transport)
    assert reply == {
        "src": 7, "dst": ASTERISK_CALLNO, "ts": 10016,
        "oseq": 2, "iseq": 4, "sub": reply_cmd,
    }
    assert call.oseqno == 3


def test_reconnecting_over_a_dead_call_places_a_new_one() -> None:
    source = SERVER.read_text(encoding="utf-8")
    stale = source.index("is stale (no audio for")
    branch = source[stale:source.index("# Send initial status", stale)]
    drop = branch.index("self._active_call = None")
    # Same branch: no sibling else between dropping the call and originating.
    assert "\n        else:" not in branch
    assert drop < branch.index("self.ami.originate(")


def test_bridge_call_uses_its_own_link_name() -> None:
    """Sharing app_rpt's default name "0" makes phone and PC evict each other."""
    source = SERVER.read_text(encoding="utf-8")
    assert 'RPT_LINK_NAME = "01"' in source
    assert source.count('application="rpt"') == source.count("self.ami.originate(") == 2
    assert source.count('data=f"{self.config.asl_node}|S|{RPT_LINK_NAME}"') == 2


def test_originate_with_application_skips_the_dialplan() -> None:
    ami = AMIClient()
    ami._logged_in = True
    sent: list[str] = []

    async def capture(message: str) -> None:
        sent.append(message)

    ami._send = capture
    asyncio.run(ami.originate(channel="IAX2/webrtc-bridge/1000", application="rpt", data="1000|S|01"))

    assert "Application: rpt\r\nData: 1000|S|01\r\n" in sent[0]
    assert "Context:" not in sent[0] and "Exten:" not in sent[0]
