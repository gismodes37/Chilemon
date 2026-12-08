"""
Node link control for the phone app (spec S11).

The Android companion asks the bridge to link the local node to a remote one
and must only be told "connected" when the bridge actually observed the link.
These tests pin the rules: node-id validation, NODE_WHITELIST parity with
``config/app.php``, the ``rpt fun`` dial plans (*3 to connect, *1 to
disconnect) and the ``rpt stats`` verification.

Run with: python -m pytest tests/companion/bridge_link_test.py -v
"""

from __future__ import annotations

import asyncio

from app.Services.WebRTCBridge.link import NodeLinker, parse_linked_nodes

STATS_WITH_NODE = """
494782 494782
Nodes currently connected to us..................: T55553
"""

STATS_EMPTY = """
494782 494782
Nodes currently connected to us..................: <NONE>
"""


class FakeAmi:
    """Minimal stand-in for AMIClient.command()."""

    def __init__(self, stats_reply: tuple[bool, str], fun_reply: tuple[bool, str] = (True, "")) -> None:
        self.calls: list[str] = []
        self._stats_reply = stats_reply
        self._fun_reply = fun_reply

    async def command(self, command: str, timeout: float = 5.0) -> tuple[bool, str]:
        self.calls.append(command)
        if command.startswith("rpt fun"):
            return self._fun_reply
        return self._stats_reply


def linker(ami: FakeAmi, whitelist: tuple[str, ...] = ()) -> NodeLinker:
    return NodeLinker(
        ami,
        "494782",
        whitelist=list(whitelist),
        poll_attempts=1,
        poll_delay=0.0,
    )


# -- rpt stats parsing -------------------------------------------------------


def test_parses_connected_nodes_line() -> None:
    assert parse_linked_nodes(STATS_WITH_NODE) == ["55553"]


def test_parses_none_as_no_links() -> None:
    assert parse_linked_nodes(STATS_EMPTY) == []


def test_missing_line_is_unknown_not_empty() -> None:
    """No line means "could not read", which must never masquerade as "no links"."""
    assert parse_linked_nodes("Command output unavailable") is None


def test_parses_echolink_style_ids() -> None:
    raw = "Nodes currently connected to us..........: T355553, T123456"
    assert parse_linked_nodes(raw) == ["355553", "123456"]


# -- connect / disconnect ----------------------------------------------------


def test_connect_runs_star_three_and_is_verified() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_WITH_NODE))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "55553"}))

    assert ami.calls == ["rpt fun 494782 *355553", "rpt stats 494782"]
    assert result["ok"] is True
    assert result["links"] == ["55553"]
    assert result["node"] == "55553"
    assert result["action"] == "connect"
    assert result["type"] == "link_result"
    assert result["error"] is None


def test_connect_not_observed_is_reported_as_failure() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "55553"}))

    assert result["ok"] is False
    assert result["error"]
    assert "55553" in result["error"]


def test_disconnect_runs_star_one() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(
        linker(ami).handle({"action": "disconnect", "node": "55553"})
    )

    assert ami.calls == ["rpt fun 494782 *155553", "rpt stats 494782"]
    assert result["ok"] is True
    assert result["links"] == []


def test_asterisk_rejection_is_surfaced() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_WITH_NODE), fun_reply=(False, "Permission denied"))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "55553"}))

    assert result["ok"] is False
    assert "Permission denied" in result["error"]


def test_unreadable_link_state_is_not_success() -> None:
    ami = FakeAmi(stats_reply=(False, "timeout"))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "55553"}))

    assert result["ok"] is False
    assert result["error"]


# -- validation --------------------------------------------------------------


def test_rejects_non_digits_without_touching_asterisk() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "12;rm"}))

    assert ami.calls == []
    assert result["ok"] is False
    assert result["error"]


def test_rejects_overlong_node() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "12345678"}))

    assert ami.calls == []
    assert result["ok"] is False


def test_rejects_local_node() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(linker(ami).handle({"action": "connect", "node": "494782"}))

    assert ami.calls == []
    assert result["ok"] is False


def test_whitelist_blocks_unlisted_node() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_WITH_NODE))

    result = asyncio.run(
        linker(ami, whitelist=("123456",)).handle({"action": "connect", "node": "55553"})
    )

    assert ami.calls == []
    assert result["ok"] is False
    assert "whitelist" in result["error"].lower()


def test_whitelist_allows_listed_node() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_WITH_NODE))

    result = asyncio.run(
        linker(ami, whitelist=("55553",)).handle({"action": "connect", "node": "55553"})
    )

    assert result["ok"] is True


def test_rejects_unknown_action() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_EMPTY))

    result = asyncio.run(linker(ami).handle({"action": "toggle", "node": "55553"}))

    assert ami.calls == []
    assert result["ok"] is False


# -- status ------------------------------------------------------------------


def test_status_action_reads_links_without_issuing_fun() -> None:
    ami = FakeAmi(stats_reply=(True, STATS_WITH_NODE))

    result = asyncio.run(linker(ami).handle({"action": "status"}))

    assert ami.calls == ["rpt stats 494782"]
    assert result["ok"] is True
    assert result["links"] == ["55553"]
