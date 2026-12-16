"""An OpenClaw lemon whose agent was removed from the gateway, which refuses every message to its
sessions and no longer has the conversation. Its brief stays attached; `brief attach --channel`
moves it to the room's new session."""

import sqlite3
from collections import abc

from ...inbox import db, unreachable
from . import sessions

REASON = (
    "Its OpenClaw agent was removed, so it can't answer. A lemon on that machine can move its "
    "brief, if it has one, to a new session."
)


def resumable(row: db.Notification) -> bool:
    return not unreachable.reason(row)


def _agent(channel: str) -> str:
    parts = sessions.session_key(channel).split(":", 2)
    return parts[1] if len(parts) > 1 else ""


def mark(conn: sqlite3.Connection, agent_ids: abc.Collection[str]) -> list[str]:
    """Record `unreachable` on each live OpenClaw row whose agent is not in *agent_ids*, clear it
    on the rest, and return the channels that became unreachable. An empty *agent_ids* changes
    nothing: a gateway that lists no agents is more likely failing than empty."""

    if not agent_ids:
        return []

    became = []
    for channel, recorded in conn.execute(
        "SELECT channel, COALESCE(json_extract(metadata, '$." + unreachable.KEY + "'), '')"
        " FROM notifications WHERE channel LIKE ? AND status != 'archived'",
        (sessions.PREFIX + "%",),
    ).fetchall():
        agent = _agent(channel)
        reason = REASON if agent and agent not in agent_ids else ""
        if reason == recorded:
            continue

        conn.execute(
            "UPDATE notifications SET metadata = json_set(metadata, '$." + unreachable.KEY + "', ?)"
            " WHERE channel = ? AND status != 'archived'",
            (reason, channel),
        )
        if reason:
            became.append(channel)
    conn.commit()
    return became
