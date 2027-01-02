"""Read-only checks before ending a lemon: the Status its caller expects, and what it runs."""

import dataclasses
import sqlite3
from collections import abc

from ... import dev_sandbox, status_registry
from ...brief import archive, status
from ...config import Config
from ...harness.openclaw import sessions
from ...inbox import db
from ...lineage import links
from ...watch import lemon_restart, registry
from .. import codex_hosted_stop
from ..restart import planning
from . import closing, done, openclaw


def _harness(row: db.Notification | None) -> planning.Owned | None:
    if row is None or not done.running(row):
        return None

    try:
        found = planning.owned(row)
    except ValueError as error:
        raise ValueError(f"Cannot tell which process to stop: {error}") from error

    planning.in_reach(found.source)
    return found


def _waiter(waiter: registry.Waiter) -> str:
    return f"{waiter.kind} waiter ({', '.join(waiter.targets)}), pid {waiter.pid}"


def build(
    conn: sqlite3.Connection,
    target: str,
    config: Config,
    expected: abc.Collection[str] = ("done",),
    by: str = "user",
    orphan_children: bool = False,
) -> dict:
    """What ending *target* does, on behalf of *by*.

    Raises LookupError for no such lemon, and ValueError when its brief's Status is none of
    *expected*, it has live children and *orphan_children* is false, its harness can't be
    told apart from what else runs in its pane, or it runs outside the sandbox this command
    runs in.
    """
    found = lemon_restart.named(conn, target)
    if found.brief is None or not found.brief.is_file():
        raise LookupError(f"{found.lemon_id} has no brief")

    state = status.split(found.brief.read_text()).status or done.NO_STATUS
    if status_registry.canonical(state.lower()) not in {
        status_registry.canonical(word.lower()) for word in expected
    }:
        raise ValueError(f"{found.lemon_id}'s Status is {state}, not {' or '.join(expected)}")

    if not orphan_children and (
        live := links.live_children_of(conn, found.lemon_id, archive.attic_dir())
    ):
        raise ValueError(
            f"{found.lemon_id} has live children: {', '.join(live)}. Hand each to another lemon"
            " with `lemonaid brief reparent CHILD --to BRIEF`, or pass --orphan-children"
        )

    row = db.get_by_channel(conn, found.channel, unread_only=False) if found.channel else None
    session_key = sessions.session_key(found.channel) if found.channel else ""
    if session_key and (why := dev_sandbox.refusal(())):  # its gateway runs it
        raise ValueError(f"Its OpenClaw session can't be archived: {why}")

    owned = None if session_key else _harness(row)
    return {
        "kind": "end",
        "lemon_id": found.lemon_id,
        "channel": found.channel,
        "brief": str(found.brief),
        "by": by,
        "expected": list(expected),
        "orphan_children": orphan_children,
        "card": bool(row and not row.is_archived),
        "sole_session": done.sole_session(conn, row),
        # Top level, as in restart's and move's plans, which recovery reads (`native.recovery_required`).
        "source": dataclasses.asdict(owned.source) if owned else None,
        "pane": dataclasses.asdict(owned.pane) if owned else None,
        "waiters": [_waiter(w) for w in lemon_restart.every(found, registry.running())],
        "archived": archive.is_archived(found.brief),
        "closing": (
            closing.preview(owned.pane, config.places.protected_sessions)
            if owned
            else "nothing to stop or close: OpenClaw runs its session only during a turn"
            if session_key
            else "leave its pane as it is: its harness has already exited"
        ),
        "openclaw_session": session_key,
        "hosted": codex_hosted_stop.find([row] if row else []),
        "doc_watches": openclaw.watched(session_key) if session_key else [],
    }
