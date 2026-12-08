"""Add a message to a Codex thread's running turn with `turn/steer`.

Only the app server that runs a turn can steer it, so this works only for a thread hosted
on the shared daemon (`daemon.py`); a `--no-daemon` terminal runs its own server.

Codex records steered input as a user message carrying the caller's client ID, but only
once the turn reads it at its next model request. Until then nobody can tell whether a
steer whose answer was lost got in, so `settle` reports UNKNOWN while the turn runs.
"""

import enum
import shlex
import subprocess
import typing as ty
from collections import abc
from pathlib import Path

from ... import process_table
from ...log import get_logger
from . import daemon

_log = get_logger("codex.steering")

_PS_TIMEOUT = 2.0
_PAGE = 10
_PAGES = 5


class Steer(enum.Enum):
    STEERED = "steered"
    NOT_SENT = "not sent"  # refused, no turn running, or no daemon: the message is not in
    UNSURE = "unsure"  # sent, with no answer: the turn may or may not have it


class Settled(enum.Enum):
    IN = "in"
    OUT = "out"
    UNKNOWN = "unknown"


def _remote(argv: abc.Sequence[str]) -> str:
    for i, word in enumerate(argv):
        if word == "--remote" and i + 1 < len(argv):
            return argv[i + 1]
        if word.startswith("--remote="):
            return word.removeprefix("--remote=")
    return ""


def address(thread: str) -> str:
    """The daemon address of the terminal that resumes *thread*, or "" when no live
    terminal shows it on a daemon.

    lemonaid starts a hosted lemon's terminal as `codex --remote unix://... resume
    <thread>` (`launch/hosted.py`), so its command line names both.
    """
    try:
        rows = process_table.listing("args", timeout=_PS_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        _log.warning("could not list processes to find thread %s's daemon: %s", thread, error)
        return ""

    for (args,) in rows:
        try:
            argv = shlex.split(args)
        except ValueError:
            argv = args.split()
        if not argv or Path(argv[0]).name != "codex" or "app-server" in argv:
            continue
        if thread not in argv:
            continue

        found = _remote(argv)
        if found.startswith(daemon.SCHEME):
            return found
    return ""


def _text(text: str) -> list[dict[str, ty.Any]]:
    return [{"type": "text", "text": text, "text_elements": []}]


def _latest(connection: daemon.Connection, thread: str) -> dict[str, ty.Any] | None:
    found = connection.ask(
        "thread/turns/list", {"threadId": thread, "limit": 1, "itemsView": "notLoaded"}
    )["data"]
    return found[0] if found else None


def _since(connection: daemon.Connection, thread: str, turn: str) -> list[dict[str, ty.Any]] | None:
    """*thread*'s turns from *turn* on, newest first, with their items; None when *turn*
    isn't among its latest `_PAGE * _PAGES`."""
    found: list[dict[str, ty.Any]] = []
    cursor = None
    for _ in range(_PAGES):
        page = connection.ask(
            "thread/turns/list",
            {"threadId": thread, "limit": _PAGE, "itemsView": "full", "cursor": cursor},
        )
        for each in page["data"]:
            found.append(each)
            if each["id"] == turn:
                return found

        cursor = page.get("nextCursor")
        if not cursor:
            return None

    return None


def _running(turn: dict[str, ty.Any] | None) -> str:
    return turn["id"] if turn and turn.get("status") == "inProgress" else ""


def running_turn(where: str, thread: str) -> str:
    """The ID of *thread*'s turn in progress on the daemon at *where*, or "" when none runs
    or the daemon can't be reached."""
    try:
        with daemon.connected(where, start=False) as connection:
            return _running(_latest(connection, thread))
    except daemon.Unreachable as error:
        _log.info("could not reach thread %s: %s", thread, error)
        return ""


def steer(where: str, thread: str, turn: str, text: str, client: str) -> Steer:
    """Add *text* to *thread*'s running *turn* on the daemon at *where*, under the client ID
    *client*. NOT_SENT only when the daemon surely doesn't have it."""
    try:
        with daemon.connected(where, start=False) as connection:
            try:
                connection.ask(
                    "turn/steer",
                    {
                        "threadId": thread,
                        "expectedTurnId": turn,
                        "clientUserMessageId": client,
                        "input": _text(text),
                    },
                )
            except daemon.Refused as error:
                _log.info("thread %s refused the steer: %s", thread, error)
                return Steer.NOT_SENT
            except daemon.Unreachable as error:
                _log.warning("steer %s into thread %s got no answer: %s", client, thread, error)
                return Steer.UNSURE

    except daemon.Unreachable as error:
        _log.info("could not steer thread %s: %s", thread, error)
        return Steer.NOT_SENT

    return Steer.STEERED


def _carries(turn: dict[str, ty.Any], client: str) -> bool:
    return any(
        item.get("type") == "userMessage" and item.get("clientId") == client
        for item in turn.get("items") or []
    )


def settle(where: str, thread: str, client: str, turn: str) -> Settled:
    """Whether the steer *client* sent into *turn* reached *thread*: IN once a turn from
    *turn* on records it, OUT once those turns have all ended without it, else UNKNOWN."""
    try:
        with daemon.connected(where, start=False) as connection:
            turns = _since(connection, thread, turn)
    except daemon.Unreachable as error:
        _log.info("could not settle steer %s into thread %s: %s", client, thread, error)
        return Settled.UNKNOWN

    if turns is None:
        return Settled.UNKNOWN

    if any(_carries(each, client) for each in turns):
        return Settled.IN

    return Settled.UNKNOWN if _running(turns[0]) else Settled.OUT
