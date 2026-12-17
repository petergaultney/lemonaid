"""Recovery of an OpenClaw lemon whose agent was removed from the gateway.

Its sessions refuse every message, so it cannot take a final turn, and it has no pane to
replace. The receiver is a new OpenClaw session started from the saved brief.
"""

import sqlite3
from collections import abc
from pathlib import Path

from ...harness.openclaw import agent_gone, sessions, sync
from ...inbox import db
from .. import attached, check


def source(conn: sqlite3.Connection, channel: str) -> tuple[Path, str, str, str, str, str]:
    """The same tuple as `coordinator.source`, with no tmux place."""
    path = attached.by_channel(conn, [channel]).get(channel)
    if path is None:
        raise ValueError("No brief is attached to this lemon")

    row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        raise ValueError("The outgoing channel has no inbox row")

    return path, "", "", "", "", str(row.metadata.get("cwd") or "")


def validate(conn: sqlite3.Connection, path: Path, channel: str, backend: str) -> None:
    if backend != "openclaw":
        raise ValueError(
            "An OpenClaw lemon's recovery starts a new OpenClaw session: use --to openclaw"
        )

    text = path.read_text()
    if problems := [*check.structure(text), *check.recorded(conn, path, text)]:
        raise ValueError("brief check failed: " + "; ".join(problems))

    try:
        agents = sync.agents(sessions.cli())
    except sessions.Unavailable as error:
        raise ValueError(f"Cannot tell whether the lemon's agent was removed: {error}") from error

    ensure_gone(agents, channel)


def ensure_gone(agents: abc.Mapping[str, sync.Agent], channel: str) -> None:
    """Raises ValueError unless *agents*, a gateway's list, shows *channel*'s agent removed."""
    if not agents:
        raise ValueError(
            "The gateway lists no agents, so its lemon's agent cannot be confirmed gone"
        )

    if (agent := agent_gone.agent_id(channel)) in agents:
        raise ValueError(
            f"Agent {agent} is still on the gateway; message the lemon, or hand off without --recover"
        )


def prompt(row: sqlite3.Row) -> str:
    return (
        "You replace an OpenClaw lemon whose agent was removed from the gateway. You do not "
        "have its conversation, and it cannot take another turn. "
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
