"""Read receipts: whether a message `tell` sent is still waiting or was received.

A message's ID is its file's name without `.md`, unique across every mailbox, so a receipt
follows a message through a reroll's forward without knowing which mailbox took it. A
sender that gave `store.send` a key finds its latest message by that key instead, and
`resend` replaces an unreceived copy without racing the lemon receiving it.
"""

import contextlib
import datetime
from collections import abc
from pathlib import Path

from .. import home
from . import steered, store

PENDING = "pending"
UNKNOWN = "unknown"
STEER_UNSETTLED = "steer unconfirmed"
QUEUE_UNSETTLED = "queue unconfirmed"


def message_id(path: Path) -> str:
    return path.stem


def _when(at: float) -> str:
    return datetime.datetime.fromtimestamp(at, datetime.UTC).isoformat(timespec="seconds")


def _held(record: steered.Unsettled) -> str:
    if record.state is steered.State.ACCEPTED:
        return f"steer accepted {_when(record.at)}"

    return QUEUE_UNSETTLED if record.state is steered.State.QUEUEING else STEER_UNSETTLED


def _receipt(pending: abc.Iterable[Path], received: abc.Iterable[Path]) -> str:
    if any(True for _ in pending):
        return PENDING

    received = list(received)
    if not received:
        return UNKNOWN

    ids = [message_id(path) for path in received]
    if held := next(filter(None, map(steered.holding, ids)), None):
        return _held(held)

    if steers := [at for each in ids if (at := steered.read_at(each)) is not None]:
        return f"steered {_when(max(steers))}"

    return f"delivered {_when(max(path.stat().st_mtime for path in received))}"


def _plain(name: str) -> bool:
    return bool(name) and "/" not in name and not name.startswith(".") and "*" not in name


def receipt(message: str) -> str:
    """`pending` while the message waits in a mailbox, `delivered <time>` once its lemon
    received it, or `unknown` when no mailbox holds it. Urgent mail steered into a Codex
    turn reads `steer accepted <time>` once the daemon took it, `steered <time>` once the
    turn read it, `steer unconfirmed` when the daemon's answer was lost, and `queue
    unconfirmed` when its fallback to the queue was cut off."""
    if not _plain(message):
        return UNKNOWN

    root = store.mailbox_root()
    return _receipt(root.glob(f"*/{message}.md"), root.glob(f"*/done/{message}.md"))


def by_key(key: str) -> str:
    """The receipt for the messages sent with *key*: `pending` while any waits."""
    if not _plain(key):
        return UNKNOWN

    root = store.mailbox_root()
    return _receipt(root.glob(f"*/*-{key}.md"), root.glob(f"*/done/*-{key}.md"))


def resend(mailbox: Path, key: str, send: abc.Callable[[], Path]) -> bool:
    """Run *send*, which sends with *key* to *mailbox*, unless a message with *key* was
    received; any copy still waiting is removed first. Holds the receive lock of every
    mailbox involved, so no receiver takes a copy between the check and the replacement.
    Returns whether it sent."""
    if not _plain(key):
        raise ValueError(f"Not a message key: {key!r}")

    with home.guard.operation(), contextlib.ExitStack() as locks:
        root = store.mailbox_root()
        held = {path.parent for path in root.glob(f"*/*-{key}.md")} | {store.forwarded(mailbox)}
        for box in sorted(held):
            locks.enter_context(store.receive_lock(box))
        if by_key(key) not in (PENDING, UNKNOWN):
            return False

        for path in root.glob(f"*/*-{key}.md"):
            path.unlink(missing_ok=True)
        send()
    return True
