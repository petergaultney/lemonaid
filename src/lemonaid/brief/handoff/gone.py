"""Recovery of a lemon whose conversation no longer exists, as its harness recorded on its row.

It cannot take a final turn and has no pane to replace, so the receiver is a new session
started from the saved brief, wherever its front end starts one.
"""

import sqlite3
from pathlib import Path

from ...harness import resumable
from ...inbox import db, unreachable
from .. import attached, check


def applies(row: db.Notification | None) -> bool:
    """Whether *row*'s lemon has no conversation to resume, so no pane is checked or replaced."""
    return row is not None and not resumable.of(row)


def source(conn: sqlite3.Connection, channel: str) -> tuple[Path, str, str, str, str, str]:
    """The same tuple as `coordinator.source`, with no tmux place."""
    path = attached.by_channel(conn, [channel]).get(channel)
    if path is None:
        raise ValueError("No brief is attached to this lemon")

    row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        raise ValueError("The outgoing channel has no inbox row")

    return path, "", "", "", "", str(row.metadata.get("cwd") or "")


def ensure_gone(conn: sqlite3.Connection, channel: str) -> str:
    """The recorded reason *channel*'s lemon is unreachable. Raises ValueError when it is not."""
    row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None or resumable.of(row):
        raise ValueError(
            "The lemon's conversation is still there; message the lemon, or hand off without --recover"
        )

    return unreachable.reason(row)


def validate(conn: sqlite3.Connection, path: Path, channel: str, backend: str) -> None:
    if backend != "openclaw":
        raise ValueError(
            "A lemon with no pane has its replacement started in OpenClaw: use --to openclaw"
        )

    text = path.read_text()
    if problems := [*check.structure(text), *check.recorded(conn, path, text)]:
        raise ValueError("brief check failed: " + "; ".join(problems))

    ensure_gone(conn, channel)


def prompt(row: sqlite3.Row, reason: str) -> str:
    return (
        f"You replace a lemon that can no longer be reached. What was recorded: {reason} "
        "You do not have its conversation, and it cannot take another turn. "
        f"Read {row['path']} as the only record of its work; it may be incomplete, and "
        f"## Handoff may be stale. Run lemonaid brief handoff accept {row['token']} first: "
        "your brief attaches only after that acknowledgement, and your watches need it. "
        "Then rearm ## Waiters and continue its task."
    )


def failure(row: sqlite3.Row, reason: str) -> str:
    return f"recovery {reason}; the outgoing lemon keeps its brief" + (
        f"; receiver {row['target']} may be running, so check it before retrying"
        if row["target"]
        else ""
    )
