"""
Node link control for the WebRTC bridge (connect / disconnect a remote node).

The Android companion asks for a link over the already-authenticated ``/ws``
channel and the bridge runs it through Asterisk's CLI (``rpt fun``), the same
dial plans the dashboard uses through ``chilemon-rpt``:

    connect    rpt fun <local> *3<remote>
    disconnect rpt fun <local> *1<remote>

A command that Asterisk accepted is not proof that the link exists, so every
request is verified against ``rpt stats <local>`` ("Nodes currently connected
to us"). ``ok`` is only ``True`` when the requested state was observed; a link
the bridge could not read is reported as a failure, never as success.

This module deliberately imports nothing but the standard library so the link
rules stay unit-testable where aiohttp/aiortc/audioop are unavailable.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Iterable, Optional

logger = logging.getLogger("webrtc-bridge.link")

# AllStarLink node ids are numeric; EchoLink-style ids are 3xxxxxx (7 digits),
# which is also the widest id `rpt fun` is expected to accept.
MAX_NODE_LEN = 7

# Mirrors the PHP parsers (AslRptService::parseDirectNodesFromStats).
_STATS_LINE = re.compile(
    r"Nodes currently connected to us\.{3,}:\s*(.*)$",
    re.MULTILINE | re.IGNORECASE,
)
_TOKEN_SPLIT = re.compile(r"[\s,]+")
_ASCII_DIGITS = re.compile(r"[0-9]+")

LINK_ACTIONS = ("connect", "disconnect")


def parse_linked_nodes(raw: str) -> Optional[list[str]]:
    """Return the node ids in ``rpt stats`` output, or ``None`` when unreadable.

    ``None`` means "could not read" and must never be confused with ``[]``
    ("nothing linked"), otherwise the bridge would report a disconnect that it
    never observed.
    """
    match = _STATS_LINE.search(raw or "")
    if match is None:
        return None

    value = match.group(1).strip()
    if value == "" or value.upper() in ("N/A", "<NONE>"):
        return []

    nodes: list[str] = []
    for token in _TOKEN_SPLIT.split(value):
        token = token.strip()
        if not token:
            continue
        # Strip the link-type prefix (T transceive, R receive, L local, ...).
        node_id = re.sub(r"^[^0-9]+", "", token)
        if node_id and _ASCII_DIGITS.fullmatch(node_id) and node_id not in nodes:
            nodes.append(node_id)
    return nodes


class NodeLinker:
    """Connects/disconnects remote nodes and verifies the resulting link state."""

    def __init__(
        self,
        ami: Any,
        asl_node: str,
        whitelist: Iterable[str] = (),
        poll_attempts: int = 5,
        poll_delay: float = 0.4,
        command_timeout: float = 5.0,
    ) -> None:
        self._ami = ami
        self._asl_node = str(asl_node)
        self._whitelist = [str(node) for node in whitelist]
        self._poll_attempts = max(1, int(poll_attempts))
        self._poll_delay = max(0.0, float(poll_delay))
        self._command_timeout = float(command_timeout)

        # Last link list the bridge actually observed. Empty also means
        # "not read yet", which is why status carries no claim until refreshed.
        self.links: list[str] = []

    # -- Public API --

    async def handle(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Run a ``{"type":"link"}`` request and return its ``link_result``."""
        action = str(payload.get("action", "")).strip().lower()
        node = str(payload.get("node", "")).strip()

        if action == "status":
            return await self._status_result()

        if action not in LINK_ACTIONS:
            return self._result(
                action,
                node,
                False,
                self.links,
                f"unsupported link action: {action or '(none)'}",
            )

        error = self._validate_node(node)
        if error is not None:
            logger.warning("Link %s %s rejected: %s", action, node, error)
            return self._result(action, node, False, self.links, error)

        # *3 = transceive, *1 = disconnect a specific node (same as the wrapper).
        prefix = "*3" if action == "connect" else "*1"
        command = f"rpt fun {self._asl_node} {prefix}{node}"
        ok, output = await self._command(command)
        if not ok:
            logger.warning("Link %s %s failed: %s", action, node, output)
            return self._result(action, node, False, self.links, output or "AMI command failed")

        expect_linked = action == "connect"
        links = await self._wait_for(node, expect_linked)
        if links is None:
            return self._result(
                action,
                node,
                False,
                self.links,
                "could not read link state (rpt stats failed)",
            )

        self.links = links
        verified = (node in links) == expect_linked
        error = None
        if not verified:
            error = (
                f"node {node} is still not linked"
                if expect_linked
                else f"node {node} is still linked"
            )
        logger.info(
            "Link %s %s: %s (links=%s)",
            action, node, "verified" if verified else "unverified", links,
        )
        return self._result(action, node, verified, links, error)

    # -- Internals --

    def _validate_node(self, node: str) -> Optional[str]:
        if node == "":
            return "node id is required"
        if _ASCII_DIGITS.fullmatch(node) is None:
            return "node id must be digits only"
        if len(node) > MAX_NODE_LEN:
            return f"node id must be at most {MAX_NODE_LEN} digits"
        if node == self._asl_node:
            return "a node cannot be linked to itself"
        if self._whitelist and node not in self._whitelist:
            return f"node {node} is not allowed by NODE_WHITELIST"
        return None

    async def _status_result(self) -> dict[str, Any]:
        links = await self._read_links()
        if links is None:
            return self._result(
                "status", "", False, self.links, "could not read link state (rpt stats failed)"
            )
        self.links = links
        return self._result("status", "", True, links, None)

    async def _wait_for(self, node: str, linked: bool) -> Optional[list[str]]:
        """Poll ``rpt stats`` until the requested link state is observed."""
        links: Optional[list[str]] = None
        for attempt in range(self._poll_attempts):
            links = await self._read_links()
            if links is not None and (node in links) == linked:
                return links
            if attempt + 1 < self._poll_attempts and self._poll_delay:
                await asyncio.sleep(self._poll_delay)
        return links

    async def _read_links(self) -> Optional[list[str]]:
        ok, output = await self._command(f"rpt stats {self._asl_node}")
        if not ok:
            logger.warning("rpt stats failed: %s", output)
            return None
        return parse_linked_nodes(output)

    async def _command(self, command: str) -> tuple[bool, str]:
        try:
            return await self._ami.command(command, timeout=self._command_timeout)
        except RuntimeError as exc:
            # AMI not logged in, or its event monitor is not running.
            return False, str(exc)
        except (ConnectionError, OSError) as exc:
            return False, f"AMI transport error: {exc}"

    @staticmethod
    def _result(
        action: str,
        node: str,
        ok: bool,
        links: list[str],
        error: Optional[str],
    ) -> dict[str, Any]:
        return {
            "type": "link_result",
            "action": action,
            "node": node,
            "ok": bool(ok),
            "links": list(links or []),
            "error": error,
        }
