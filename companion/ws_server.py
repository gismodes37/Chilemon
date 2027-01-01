"""
companion/ws_server.py -- Localhost WebSocket server for browser communication.

Accepts connections from the ChileMon dashboard on localhost.
JSON-only protocol (no binary audio):
- Browser -> Companion: PTT key/unkey, DTMF, status request
- Companion -> Browser: Connection status, audio level metadata, errors
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Optional

try:
    from aiohttp import web
except ImportError:
    web = None  # type: ignore[assignment]

logger = logging.getLogger("companion.ws")

# Message types (browser -> companion)
MSG_PTT = "ptt"
MSG_DTMF = "dtmf"
MSG_STATUS = "status"
MSG_CALL = "call"
MSG_HOST = "host"
MSG_VOLUME = "volume"
MSG_AUDIO_DEVICES = "audio_devices"

# Message types (companion -> browser)
MSG_STATUS_RESP = "status"
MSG_AUDIO_LEVEL = "audio_level"
MSG_AUDIO_DEVICE_LIST = "audio_device_list"
MSG_ERROR = "error"


def _clamp_volume(value) -> float:
    """Accept dashboard slider values 0..2, ignore junk and NaN."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 1.0
    if number != number:
        return 1.0
    return max(0.0, min(2.0, number))


def _clean_device_name(value) -> str:
    """Accept a live device name; map "Automático" and junk to an empty override."""
    if not isinstance(value, str):
        return ""
    name = value.strip()
    if not name or len(name) > 128 or any(ord(char) < 32 for char in name):
        return ""
    if name.casefold() in {"auto", "automático", "automatico"}:
        return ""
    return name


def _clamp_boost_db(value) -> float:
    """Accept a dashboard dB boost in -30..60, ignore junk and NaN."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number:
        return 0.0
    return max(-30.0, min(60.0, number))


class WSServer:
    """Localhost WebSocket server for browser ↔ companion communication.

    Provides:
    - PTT key/unkey forwarding to session
    - DTMF digit forwarding
    - Status broadcasting to all connected browser tabs
    - Audio level metadata for visualizer
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9093,
    ) -> None:
        self._host = host
        self._port = port
        self._app: Any = None
        self._runner: Any = None
        self._site: Any = None
        self._peers: set[Any] = set()
        # Dashboard tab that is keying the transmitter
        self._ptt_peer: Any = None

        # Callbacks (wired by main.py)
        self.on_ptt_key: Optional[Callable[[], Awaitable[None]]] = None
        self.on_ptt_unkey: Optional[Callable[[], Awaitable[None]]] = None
        self.on_dtmf: Optional[Callable[[str], None]] = None
        self.on_status_request: Optional[Callable[[], dict]] = None
        self.on_call: Optional[Callable[[str], Awaitable[None]]] = None
        self.on_hangup: Optional[Callable[[], Awaitable[None]]] = None
        self.on_host: Optional[Callable[[str], Awaitable[None]]] = None
        self.on_volume: Optional[Callable[[float, float], None]] = None
        self.on_audio_devices_request: Optional[Callable[[], Awaitable[dict]]] = None
        self.on_audio_device_select: Optional[
            Callable[[str, str], Awaitable[None]]
        ] = None

    # -- Lifecycle --

    async def start(self) -> None:
        """Start the aiohttp server on localhost."""
        if web is None:
            logger.error("aiohttp not installed — WS server disabled")
            return

        self._app = web.Application()

        # CORS middleware — permite fetch desde cualquier origen (localhost-only)
        # Necesario porque el dashboard se sirve via HTTPS y el companion via HTTP
        @web.middleware
        async def cors_middleware(request: Any, handler: Any) -> Any:
            try:
                resp = await handler(request)
                resp.headers["Access-Control-Allow-Origin"] = "*"
                resp.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
                resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
                return resp
            except Exception:
                raise

        self._app.middlewares.append(cors_middleware)

        self._app.router.add_get("/ws", self._handle_ws)
        self._app.router.add_get("/health", self._handle_health)

        self._runner = web.AppRunner(self._app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self._host, self._port)
        await self._site.start()
        logger.info("WS server listening on %s:%d", self._host, self._port)

    async def stop(self) -> None:
        """Stop the server and disconnect all peers."""
        for ws in list(self._peers):
            try:
                await ws.close()
            except Exception:
                pass
        self._peers.clear()

        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
        logger.info("WS server stopped")

    # -- Handlers --

    async def _handle_ws(self, request: Any) -> Any:
        """WebSocket handler — accepts connection, routes messages."""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self._peers.add(ws)
        peer = request.remote
        logger.info("WS client connected: %s (%d peers)", peer, len(self._peers))

        # Send initial status
        await self._send_status(ws)

        try:
            async for msg in ws:
                if msg.type == web.WSMsgType.TEXT:
                    await self._handle_message(ws, msg.data)
                elif msg.type in (web.WSMsgType.CLOSE, web.WSMsgType.ERROR):
                    break
        except Exception as exc:
            logger.debug("WS handler error: %s", exc)
        finally:
            self._peers.discard(ws)
            logger.info("WS client disconnected: %s (%d peers)", peer, len(self._peers))
            # A tab close or network drop delivers no 'ptt unkey' message. If
            # this was the tab on the air, or the last one, release PTT
            # immediately so the node does not stay keyed with a hot mic
            # feeding the remote end. Other open tabs must not prevent it.
            on_air = self._ptt_peer is ws
            if on_air:
                self._ptt_peer = None
            if (on_air or not self._peers) and self.on_ptt_unkey:
                try:
                    await self.on_ptt_unkey()
                except Exception as exc:
                    logger.warning("Failed to unkey on WS disconnect: %s", exc)

        return ws

    async def _handle_health(self, request: Any) -> Any:
        """Health check endpoint."""
        return web.json_response({"status": "ok", "peers": len(self._peers)})

    async def _handle_message(self, ws: Any, data: str) -> None:
        """Route incoming JSON messages."""
        try:
            payload: dict[str, Any] = json.loads(data)
        except json.JSONDecodeError:
            return

        msg_type = payload.get("type", "")

        if msg_type == MSG_PTT:
            action = payload.get("action", "")
            if action == "key" and self.on_ptt_key:
                self._ptt_peer = ws
                await self.on_ptt_key()
            elif action == "unkey" and self.on_ptt_unkey:
                self._ptt_peer = None
                await self.on_ptt_unkey()

        elif msg_type == MSG_DTMF:
            digit = payload.get("digit", "")
            if digit and self.on_dtmf:
                self.on_dtmf(digit)

        elif msg_type == MSG_CALL:
            action = payload.get("action", "")
            if action == "hangup":
                if self.on_hangup:
                    await self.on_hangup()
            else:
                node = payload.get("node", "")
                if node and self.on_call:
                    await self.on_call(node)

        elif msg_type == MSG_HOST:
            host = str(payload.get("host", "")).strip()
            if host and self.on_host:
                await self.on_host(host)

        elif msg_type == MSG_VOLUME:
            rx = _clamp_volume(payload.get("rx", 1.0))
            tx = _clamp_volume(payload.get("tx", 1.0))
            boost_db = _clamp_boost_db(payload.get("txBoostDb", 0.0))
            replay = payload.get("replay") is True
            if self.on_volume:
                # The keyword is only sent for a replay so existing three
                # argument callbacks keep working for ordinary slider moves.
                if replay:
                    self.on_volume(rx, tx, boost_db, replay=True)
                else:
                    self.on_volume(rx, tx, boost_db)

        elif msg_type == MSG_AUDIO_DEVICES:
            action = payload.get("action", "")
            if action == "list" and self.on_audio_devices_request:
                devices = await self.on_audio_devices_request()
                await self._send_json(ws, {
                    "type": MSG_AUDIO_DEVICE_LIST,
                    **devices,
                })
            elif action == "select" and self.on_audio_device_select:
                input_device = _clean_device_name(payload.get("input"))
                output_device = _clean_device_name(payload.get("output"))
                await self.on_audio_device_select(input_device, output_device)

        elif msg_type == MSG_STATUS:
            await self._send_status(ws)

    # -- Broadcasting --

    async def broadcast_status(self, status: dict) -> None:
        """Send status update to all connected peers."""
        msg = json.dumps({
            "type": MSG_STATUS_RESP,
            **status,
        })
        await self._broadcast(msg)

    async def broadcast_audio_level(
        self, rms: float, spectrum: list[float], direction: str = "tx"
    ) -> None:
        """Send audio level metadata to all connected peers for visualizer.

        ``dir`` is additive (S7); existing fields keep their names and types,
        and the default keeps two-argument callers working.
        """
        msg = json.dumps({
            "type": MSG_AUDIO_LEVEL,
            "rms": rms,
            "spectrum": spectrum,
            "dir": direction,
        })
        await self._broadcast(msg)

    async def broadcast_audio_devices(self, devices: dict) -> None:
        """Send the current device inventory and selection to all peers."""
        await self._broadcast(json.dumps({
            "type": MSG_AUDIO_DEVICE_LIST,
            **devices,
        }))

    async def _send_json(self, ws: Any, payload: dict) -> None:
        """Best-effort JSON send to one peer."""
        try:
            await ws.send_str(json.dumps(payload))
        except Exception:
            pass

    async def _send_status(self, ws: Any) -> None:
        """Send current status to a single peer."""
        if self.on_status_request is None:
            return
        await self._send_json(ws, {
            "type": MSG_STATUS_RESP,
            **self.on_status_request(),
        })

    async def _broadcast(self, msg: str) -> None:
        """Send a string message to all connected peers."""
        dead: list[Any] = []
        for ws in self._peers:
            try:
                await ws.send_str(msg)
            except (ConnectionResetError, ConnectionError):
                dead.append(ws)
            except Exception as exc:
                logger.debug("Broadcast error: %s", exc)
                dead.append(ws)
        for ws in dead:
            self._peers.discard(ws)
