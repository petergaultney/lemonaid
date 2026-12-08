"""Which messages went to a Codex turn by `turn/steer`, and which steers are still unsettled.

Each steer is recorded as an `Unsettled` record holding its text and turn before it is
sent, and kept until the delivery service (`codex_urgent.settle`) learns whether a turn
read it: even an answered steer is dropped if its turn ends before the model reads it.
While a record holds a message, and after it is settled (by a `handed` mark written as
the record is released), a delivery that retries the message only moves it. The record is
rewritten as QUEUEING before its fallback to the queue, so a process stopped mid-queue
leaves it unconfirmed rather than queued twice.
"""

import contextlib
import dataclasses
import enum
import fcntl
import json
import time
import typing as ty
from collections import abc
from pathlib import Path

from ..log import get_logger
from . import store

_log = get_logger("messages.steered")


class State(enum.StrEnum):
    SENT = "sent"  # no answer came, so the daemon may or may not have it
    ACCEPTED = "accepted"  # the daemon took it; its turn may not have read it yet
    QUEUEING = "queueing"  # its turn ended without it, and the text went to `codex queue`


@dataclasses.dataclass(frozen=True)
class Unsettled:
    thread: str
    address: str  # the daemon the steer went to
    turn: str
    client: str  # the steer's client message ID, which Codex records with it
    text: str
    messages: tuple[str, ...]  # message IDs
    state: State
    at: float = dataclasses.field(default_factory=time.time)


def _root() -> Path:
    return store.mailbox_root() / ".steered"


def _read(message: str) -> Path:
    return _root() / "read" / message


def _handed(message: str) -> Path:
    return _root() / "handed" / message


def _unsettled_dir() -> Path:
    return _root() / "unsettled"


def _mark(paths: abc.Iterable[Path]) -> None:
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


def mark_read(messages: abc.Iterable[str]) -> None:
    _mark(_read(message) for message in messages)


def read_at(message: str) -> float | None:
    try:
        return _read(message).stat().st_mtime
    except FileNotFoundError:
        return None


def _path(client: str) -> Path:
    return _unsettled_dir() / f"{client}.json"


def _write(record: Unsettled) -> None:
    directory = _unsettled_dir()
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f".{record.client}.tmp"
    temporary.write_text(json.dumps(dataclasses.asdict(record)))
    temporary.replace(_path(record.client))


def _load(path: Path) -> Unsettled | None:
    try:
        found: dict[str, ty.Any] = json.loads(path.read_text())
        return Unsettled(
            **{**found, "messages": tuple(found["messages"]), "state": State(found["state"])}
        )
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError) as error:
        _log.warning("skipping unreadable steer record %s: %s", path, error)
        return None


@contextlib.contextmanager
def locked() -> abc.Iterator[None]:
    """Held across each record's change of state, so a sender and a settler never both
    act on one steer. Each call opens its own file, so threads exclude each other too."""
    _root().mkdir(parents=True, exist_ok=True)
    with open(_root() / ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def unsettled() -> abc.Iterator[Unsettled]:
    for path in sorted(_unsettled_dir().glob("*.json")):
        if (record := _load(path)) is not None:
            yield record


def current(record: Unsettled) -> Unsettled | None:
    return _load(_path(record.client))


def holding(message: str) -> Unsettled | None:
    return next((record for record in unsettled() if message in record.messages), None)


def handed(message: str) -> bool:
    """Whether *message* went to a steer, so a delivery must not send it again: a record
    holds it, or held it and was settled.

    The record is read first: `release` marks before it deletes, so a release between the
    two reads still leaves one of them true.
    """
    return holding(message) is not None or _handed(message).exists()


def hold(record: Unsettled) -> None:
    """Record a steer before it is sent, or change its state."""
    _write(record)


def release(record: Unsettled) -> None:
    """Settle a steer, leaving its messages marked `handed`."""
    _mark(_handed(message) for message in record.messages)
    _path(record.client).unlink(missing_ok=True)


def withdraw(record: Unsettled) -> None:
    """Forget a steer that surely reached nobody, so its messages are delivered as usual."""
    _path(record.client).unlink(missing_ok=True)
