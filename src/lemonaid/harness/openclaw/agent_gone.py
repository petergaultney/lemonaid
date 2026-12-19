"""An OpenClaw lemon whose agent was removed from the gateway, which refuses every message to its
sessions. Its brief stays attached; `brief attach --channel` moves it to the room's new session."""

import sqlite3
from collections import abc

from ...inbox import db
from . import sessions

KEY = "agent_gone"
MESSAGE = (
    "Its OpenClaw agent was removed, so it can't answer. A lemon on that machine can move its "
    "brief, if it has one, to a new session."
)


def gone(row: db.Notification) -> bool:
    return bool(row.metadata.get(KEY))


def _agent(channel: str) -> str:
    parts = sessions.session_key(channel).split(":", 2)
    return parts[1] if len(parts) > 1 else ""


def mark(conn: sqlite3.Connection, agent_ids: abc.Collection[str]) -> list[str]:
    """Set `agent_gone` on each live OpenClaw row, and return the channels that became gone.
    An empty *agent_ids* changes nothing: a gateway that lists no agents is more likely failing
    than empty."""

    if not agent_ids:
        return []

    became = []
    for channel, flagged in conn.execute(
        "SELECT channel, COALESCE(json_extract(metadata, '$." + KEY + "'), 0) FROM notifications"
        " WHERE channel LIKE ? AND status != 'archived'",
        (sessions.PREFIX + "%",),
    ).fetchall():
        gone = bool(_agent(channel)) and _agent(channel) not in agent_ids
        if gone == bool(flagged):
            continue

        conn.execute(
            "UPDATE notifications SET metadata = json_set(metadata, '$." + KEY + "', json(?))"
            " WHERE channel = ? AND status != 'archived'",
            ("true" if gone else "false", channel),
        )
        if gone:
            became.append(channel)
    conn.commit()
    return became
