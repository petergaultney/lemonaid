"""Mail for a busy Codex lemon: steer it into the running turn, else queue it.

Mail for a lemon on Codex's shared daemon goes into its running turn, which reads it at its next model request instead of after the turn ends. An
idle thread, a refused steer or a lemon on its own server gets the normal queue. Codex
drops a steer whose turn ends before reading it, so a steer is done with only once a turn
records it; one that its turn missed, or that can't be checked, is queued. A message may
so arrive twice, but is never lost.
"""

import dataclasses
import json
import time
import uuid
from collections import abc
from pathlib import Path

from .. import dev_sandbox
from ..harness.codex import steering
from ..log import get_logger
from . import store

_log = get_logger("messages.codex_steer")

CHECK_EVERY = 10.0  # seconds between checks of a steer its turn hasn't read yet


@dataclasses.dataclass(frozen=True)
class Steered:
    address: str  # the daemon it went to
    thread: str
    turn: str
    client: str  # its client message ID, which Codex records with it
    text: str


def steer(thread: str, text: str, queue: abc.Callable[[str], None]) -> Steered | None:
    """Steer *text* into *thread*'s running turn, or *queue* it and return None."""
    # Steering reaches only the shared daemon, which is outside any sandbox (`codex.outside`).
    where = "" if dev_sandbox.refusal(()) else steering.address(thread)
    turn = steering.running_turn(where, thread) if where else ""
    client = f"lemonaid-{uuid.uuid4().hex}"
    if turn and steering.steer(where, thread, turn, text, client):
        _log.info("steered %s into thread %s, turn %s", client, thread, turn)
        return Steered(where, thread, turn, client, text)

    queue(text)
    return None


def settled(steered: Steered, queue: abc.Callable[[str], None]) -> bool:
    """Whether *steered* is done with: a turn read it, or its text went to *queue* once
    its turn and every turn since ended without it."""
    found = steering.settle(steered.address, steered.thread, steered.client, steered.turn)
    if found is steering.Settled.RUNNING:
        return False

    if found is steering.Settled.OUT:
        _log.info("steer %s missed thread %s; queueing it", steered.client, steered.thread)
        queue(steered.text)
    return True


def wait(
    steered: Steered, queue: abc.Callable[[str], None], pause: abc.Callable[[float], None]
) -> None:
    while not settled(steered, queue):
        pause(CHECK_EVERY)


def _path(message: str) -> Path:
    return store.mailbox_root() / ".steering" / f"{message}.json"


def held(message: str) -> Steered | None:
    """The steer that carried *message* (an ID) while it stays pending in its mailbox."""
    try:
        return Steered(**json.loads(_path(message).read_text()))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as error:
        _log.warning("sending %s again; its steer record is unreadable: %s", message, error)
        return None


def hold(message: str, steered: Steered) -> None:
    path = _path(message)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dataclasses.asdict(steered)))


def due(message: str) -> bool:
    """Whether *message*'s held steer was last checked at least `CHECK_EVERY` ago."""
    try:
        return time.time() - _path(message).stat().st_mtime >= CHECK_EVERY
    except FileNotFoundError:
        return True


def checked(message: str) -> None:
    _path(message).touch()


def release(message: str) -> None:
    _path(message).unlink(missing_ok=True)
