"""An OpenClaw lemon's time is its conversation's newest message, sent or received, as a Claude
lemon's is the end of its last turn.

OpenClaw's own clocks miss some messages: `lastInteractionAt` moves when someone writes, and
neither it nor `lastActivityAt` moves when a cron job or another session posts into the
conversation. Its `updatedAt` moves for all of them, and for heartbeats and compactions too, so
the conversation is read whenever that has moved since it was last read.
"""

import sqlite3
from collections import abc

from ...log import get_logger
from . import sessions

_log = get_logger("openclaw.dated")

_READ = "openclaw_read_ms"  # metadata: the session's clock when its conversation was last read

NewestMessage = abc.Callable[[str, float], float]
"""When a session's newest message after a time was written, both in seconds, or 0 for none;
raises OSError when the conversation can't be read."""


def unread(session_key: str, since: float) -> float:
    """A `NewestMessage` that reads nothing, leaving each lemon its last message from someone."""
    return 0.0


def _clock(found: sessions.Session) -> int:
    return max(found.updated_ms, found.interacted_ms)


def _newest(
    found: sessions.Session, since: float, newest: NewestMessage
) -> tuple[float, int | None]:
    """Its newest message, and the clock to record as read, None when it couldn't be."""
    try:
        return newest(found.key, since) or found.interacted_ms / 1000, _clock(found)
    except OSError as error:
        _log.warning("can't read %s's conversation: %s", found.key, error)
        return found.interacted_ms / 1000, None


def dated(
    conn: sqlite3.Connection,
    found: abc.Iterable[sessions.Session],
    added: abc.Set[str],
    newest: NewestMessage,
) -> list[str]:
    """Move each lemon's time (`created_at`) up to its conversation's newest message, or set it
    there for the *added* channels, whose time is when they were added; leaving status alone.
    Returns the channels changed."""
    rows = [
        (each, sessions.channel(each.key), row)
        for each in found
        if (
            row := conn.execute(
                "SELECT id, created_at, COALESCE(json_extract(metadata, '$." + _READ + "'), 0)"
                " FROM notifications"
                " WHERE id = (SELECT MAX(id) FROM notifications WHERE channel = ?)",
                (sessions.channel(each.key),),
            ).fetchone()
        )
    ]
    conn.commit()  # no write lock while the gateway answers
    read = [
        (channel, row, channel in added, *_newest(each, 0 if channel in added else row[1], newest))
        for each, channel, row in rows
        if _clock(each) > row[2] or channel in added
    ]
    for _, (row_id, created_at, was_read), new, at, clock in read:
        conn.execute(
            "UPDATE notifications SET"
            " created_at = CASE WHEN created_at < :at OR :added THEN :at ELSE created_at END,"
            " metadata = json_set(COALESCE(metadata, '{}'), '$." + _READ + "', :read)"
            " WHERE id = :id",
            {"at": at or created_at, "added": new, "read": clock or was_read, "id": row_id},
        )
    conn.commit()
    return [channel for channel, row, new, at, _ in read if at and (row[1] < at or new)]
