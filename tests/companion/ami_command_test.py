"""
AMI ``Action: Command`` request/reply correlation.

The node-link feature runs Asterisk CLI commands through AMI. Replies arrive on
the same socket the event monitor reads, so the only way to know whether a
command was accepted (or refused, e.g. a manager user without ``command``
write permission) is to correlate by ``ActionID``. These tests pin that
contract without a live Asterisk.

Run with: python -m pytest tests/companion/ami_command_test.py -v
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.Services.WebRTCBridge.ami_client import AMIClient, _command_output


def _reply(action_id: str, response: str, lines: tuple[str, ...] = (), message: str = "") -> str:
    body = [f"Response: {response}", "Privilege: Command", f"ActionID: {action_id}"]
    if message:
        body.append(f"Message: {message}")
    body.extend(f"Line{index}: {line}" for index, line in enumerate(lines, start=1))
    body.append("--END COMMAND--")
    return "\r\n".join(body) + "\r\n\r\n"


def _action_id(message: str) -> str:
    for line in message.split("\r\n"):
        if line.startswith("ActionID: "):
            return line.split(": ", 1)[1]
    raise AssertionError(f"no ActionID in {message!r}")


async def _client(responder: Any) -> AMIClient:
    ami = AMIClient()
    ami._logged_in = True
    ami._monitor_task = asyncio.ensure_future(asyncio.sleep(30))

    async def fake_send(message: str) -> None:
        # Emulate the monitor consuming the socket and resolving the caller.
        ami._dispatch_event(responder(_action_id(message)))

    ami._send = fake_send  # type: ignore[method-assign]
    return ami


def test_command_returns_cli_output() -> None:
    async def scenario() -> tuple[bool, str]:
        ami = await _client(lambda action_id: _reply(action_id, "Follows", ("494782", "T55553")))
        try:
            return await ami.command("rpt stats 494782")
        finally:
            ami._monitor_task.cancel()

    ok, output = asyncio.run(scenario())

    assert ok is True
    assert output.splitlines() == ["494782", "T55553"]


def test_command_surfaces_asterisk_refusal() -> None:
    async def scenario() -> tuple[bool, str]:
        ami = await _client(
            lambda action_id: _reply(action_id, "Error", message="Permission denied")
        )
        try:
            return await ami.command("rpt fun 494782 *355553")
        finally:
            ami._monitor_task.cancel()

    ok, output = asyncio.run(scenario())

    assert ok is False
    assert "Permission denied" in output


def test_command_refuses_without_monitor() -> None:
    """Nothing would read the reply, so it must fail instead of hanging."""
    ami = AMIClient()
    ami._logged_in = True

    with pytest.raises(RuntimeError):
        asyncio.run(ami.command("rpt stats 494782"))


def test_command_refuses_when_not_logged_in() -> None:
    ami = AMIClient()

    with pytest.raises(RuntimeError):
        asyncio.run(ami.command("rpt stats 494782"))


def test_lost_connection_resolves_pending_command() -> None:
    """A dropped AMI socket must not leave callers waiting for the timeout."""

    async def scenario() -> dict[str, str]:
        ami = AMIClient()
        future: asyncio.Future[dict[str, str]] = asyncio.get_running_loop().create_future()
        ami._pending_commands["bridge-command/x"] = future
        ami._close_transport()
        return await future

    response = asyncio.run(scenario())

    assert response["Response"] == "Error"
    assert "connection lost" in response["Message"]


def test_command_output_ignores_unrelated_fields() -> None:
    params = {
        "Response": "Follows",
        "Privilege": "Command",
        "Line2": "second",
        "Line1": "first",
        "LineX": "not-a-line",
    }

    assert _command_output(params) == "first\nsecond"


# Asterisk 22 (AMI 11.0.0) answers `Action: Command` with repeated `Output:`
# fields, not `Line1..LineN`. A dict collapses them (only the last, empty one
# survives), so the raw block has to be parsed in order. This is the exact
# reply shape `rpt stats` produced on the Pi.
ASTERISK22_STATS_REPLY = (
    "Response: Success\r\n"
    "ActionID: {action_id}\r\n"
    "Message: Command output follows\r\n"
    "Output: ************************ NODE 494782 STATISTICS *************************\r\n"
    "Output: \r\n"
    "Output: Nodes currently connected to us..................: 55553\r\n"
    "Output: Autopatch........................................: ENABLED\r\n"
    "Output: \r\n"
    "\r\n"
)


def test_command_returns_repeated_output_fields() -> None:
    """Asterisk 22 sends `Output:` lines; the caller must receive all of them."""

    async def scenario() -> tuple[bool, str]:
        ami = await _client(
            lambda action_id: ASTERISK22_STATS_REPLY.format(action_id=action_id)
        )
        try:
            return await ami.command("rpt stats 494782")
        finally:
            ami._monitor_task.cancel()

    ok, output = asyncio.run(scenario())

    assert ok is True
    assert "Nodes currently connected to us..................: 55553" in output
    assert "Autopatch........................................: ENABLED" in output


def test_command_output_prefers_ordered_output_fields() -> None:
    params = {
        "Response": "Success",
        "Message": "Command output follows",
        "__raw__": (
            "Response: Success\r\n"
            "Message: Command output follows\r\n"
            "Output: first\r\n"
            "Output: \r\n"
            "Output: second\r\n"
        ),
    }

    assert _command_output(params) == "first\n\nsecond"
