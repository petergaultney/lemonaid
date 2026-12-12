"""Sessions lemonaid is told never to track.

A session is untracked when whoever starts it sets `LEMONAID_UNTRACKED=1`, which every
hook command run inside it honors, or once `lemonaid lemon untrack` marks its channel.
Unset means tracked.
"""

import functools
import os
import sqlite3
import typing as ty
from collections import abc

from .inbox.channel import channel_id

ENV = "LEMONAID_UNTRACKED"

_FALSE = ("", "0", "false", "no", "off")


def by_environment() -> bool:
    """Whether the calling process was started inside an untracked session."""
    return os.environ.get(ENV, "").strip().lower() not in _FALSE


def is_marked(conn: sqlite3.Connection, channel: str) -> bool:
    return (
        conn.execute("SELECT 1 FROM untracked_channels WHERE channel = ?", (channel,)).fetchone()
        is not None
    )


def mark(conn: sqlite3.Connection, channel: str) -> None:
    conn.execute("INSERT OR IGNORE INTO untracked_channels (channel) VALUES (?)", (channel,))
    conn.commit()


def mark_session(conn: sqlite3.Connection, harness: str, session_id: str) -> None:
    """Mark a session's channel from a hook in an untracked session; no inbox row is made."""
    mark(conn, channel_id(harness, session_id))


def forget(conn: sqlite3.Connection, channel: str) -> int:
    """Mark *channel* untracked and drop what lemonaid recorded of it; the rows removed.

    The mark and the deletions commit together, under the write lock.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    conn.execute("INSERT OR IGNORE INTO untracked_channels (channel) VALUES (?)", (channel,))
    removed = sum(
        conn.execute(sql, params).rowcount
        for sql, params in (
            ("DELETE FROM notifications WHERE channel = ?", (channel,)),
            ("DELETE FROM pins WHERE channel = ?", (channel,)),
            ("DELETE FROM session_emoji WHERE channel = ?", (channel,)),
            ("DELETE FROM lemon_group_members WHERE lemon_id = ?", (channel,)),
            ("DELETE FROM lemon_parents WHERE lemon_id = ? OR parent_id = ?", (channel, channel)),
            ("DELETE FROM tree_grafts WHERE lemon = ? OR onto = ?", (channel, channel)),
            ("DELETE FROM archived_channels WHERE channel = ?", (channel,)),
            ("DELETE FROM brief_handoff_sessions WHERE channel = ?", (channel,)),
        )
    )
    conn.commit()
    return removed


def unmark(conn: sqlite3.Connection, channel: str) -> bool:
    removed = conn.execute("DELETE FROM untracked_channels WHERE channel = ?", (channel,)).rowcount
    conn.commit()
    return bool(removed)


def hook(func: abc.Callable[..., None]) -> abc.Callable[..., None]:
    """Make a tracking hook command do nothing in an untracked session.

    Hooks that only deliver instructions (`hooks docs`) are not wrapped.
    """

    @functools.wraps(func)
    def run(*args: ty.Any, **kwargs: ty.Any) -> None:
        if by_environment():
            return

        func(*args, **kwargs)

    return run
