"""Which brief file belongs to which harness session.

A brief is attached to one inbox channel - one Claude session or Codex thread -
so it follows that lemon through compaction and resume, and two lemons sharing
a place each have their own. An attachment can also wait for a lemon that has
not started: on the launch token its launcher put in its environment, which its
hooks record in any terminal, or on a tmux window, for the first lemon that
starts there after it was requested. A launcher in tmux records both, since the
watcher can place a lemon in its window before any hook has run.

"Starts after" means a channel that was not live when the brief was
requested: a new one, or one revived from the archive. Timestamps and row ids
can't say it: a notification on an existing channel refreshes that row's
`created_at`, and a revived session keeps its old row.
"""

import dataclasses
import json
import sqlite3
import time
from collections import abc
from pathlib import Path

from .. import launch_token
from ..bookmark import marks
from ..inbox import db, ended, pins
from . import pending_gate, session

_PENDING_DAYS = 15


@dataclasses.dataclass(frozen=True)
class Attachment:
    path: Path
    channel: str  # "" while pending
    tmux_session: str
    tmux_window: str
    notification: db.Notification | None
    attached_at: float = 0.0  # 0 while pending
    requested_at: float = 0.0  # when a pending brief was requested; 0 once attached
    pending_window_id: str = ""  # the tmux window a pending brief waits on


def attach(conn: sqlite3.Connection, channel: str, path: Path) -> str:
    """Attach *path* to *channel*, which takes over the pin of the channel it moved from.
    A lost or crashed lemon it moved from is archived as replaced.

    Returns the channel it moved from, or "".
    """
    previous = conn.execute(
        "SELECT channel FROM session_briefs WHERE path = ? AND channel != ?",
        (str(path), channel),
    ).fetchone()
    conn.execute("DELETE FROM session_briefs WHERE path = ?", (str(path),))
    conn.execute("DELETE FROM pending_briefs WHERE path = ?", (str(path),))
    conn.execute(
        "INSERT OR REPLACE INTO session_briefs (channel, path, attached_at) VALUES (?, ?, ?)",
        (channel, str(path), time.time()),
    )
    conn.commit()
    if not previous:
        return ""

    pins.carry(conn, previous["channel"], channel)
    old = db.get_by_channel(conn, previous["channel"], unread_only=False)
    if old is not None and not old.is_archived and ended.revivable(old.metadata):
        # A restore would otherwise bring the old conversation back beside the new one.
        db.archive_channel(
            conn, old.channel, f"its brief moved to {channel}", cause=ended.REPLACED, by="brief"
        )
    return previous["channel"]


def detach(conn: sqlite3.Connection, channel: str) -> Path | None:
    """Remove *channel*'s brief, returning the path it had."""
    row = conn.execute("SELECT path FROM session_briefs WHERE channel = ?", (channel,)).fetchone()
    conn.execute("DELETE FROM session_briefs WHERE channel = ?", (channel,))
    conn.commit()
    return Path(row["path"]) if row else None


def live_channels(conn: sqlite3.Connection) -> list[str]:
    """The channels live and placed in tmux now; a lemon on any other channel starts, returns,
    or is first placed after this. Only a brief waiting on a tmux window needs them.

    A lemon already running but not yet placed - a Codex whose row the watcher hasn't
    located - is left out, so it can still claim a brief waiting on its window.
    """
    return [
        row["channel"]
        for row in conn.execute(
            "SELECT DISTINCT channel FROM notifications WHERE status != 'archived' "
            "AND json_extract(metadata, '$.tmux_session') IS NOT NULL ORDER BY channel"
        )
    ]


def all_channels(conn: sqlite3.Connection) -> list[str]:
    """Every channel not archived, placed or not. The snapshot a lookup by terminal must exclude,
    since a row on that terminal can exist without a tmux window."""
    return [
        row["channel"]
        for row in conn.execute(
            "SELECT DISTINCT channel FROM notifications WHERE status != 'archived' ORDER BY channel"
        )
    ]


def started_in_pane(conn: sqlite3.Connection, tty: str, live_before: abc.Iterable[str]) -> str:
    """The channel that started on terminal *tty* after *live_before*, or ""."""
    live = list(live_before)
    row = conn.execute(
        f"""
        SELECT channel FROM notifications
        WHERE json_extract(metadata, '$.tty') = ?
          AND channel LIKE 'codex:%'
          AND status != 'archived'
          AND channel NOT IN ({",".join("?" * len(live))})
          AND channel NOT IN (SELECT channel FROM session_briefs)
          AND channel NOT LIKE ? || '%'
        ORDER BY id LIMIT 1
        """,
        (tty, *live, marks.PREFIX),
    ).fetchone()
    return row["channel"] if row else ""


def attach_pending(
    conn: sqlite3.Connection,
    tmux_session: str,
    tmux_window: str,
    path: Path,
    live_before: abc.Iterable[str],
    tmux_window_id: str = "",
    name: str = "",
    token: str = "",
) -> None:
    """Attach *path* to the first lemon whose hooks record *token*, else the first in this
    tmux window on a channel not in *live_before*.

    Either the token or the window may be "", not both. *tmux_window_id* follows the
    window if tmux renumbers it; without one, the window is the index *tmux_window*.
    A *name* is given to the lemon's session when it claims the brief.
    """
    conn.execute(
        """
        INSERT OR REPLACE INTO pending_briefs
            (launch_token, tmux_session, tmux_window, path, tmux_window_id, live_before,
             requested_at, name)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            token,
            tmux_session,
            tmux_window,
            str(path),
            tmux_window_id,
            json.dumps(sorted(set(live_before))),
            time.time(),
            name,
        ),
    )
    conn.commit()


def _where_now(row: sqlite3.Row) -> tuple[str, str]:
    """The pending row's window as (session, index), following its ID when tmux knows it."""
    if row["tmux_window_id"]:
        now = session.window_location(row["tmux_window_id"])
        if now[0]:
            return now

    return row["tmux_session"], row["tmux_window"]


def _first_with_token(conn: sqlite3.Connection, token: str) -> str:
    row = conn.execute(
        f"""
        SELECT channel FROM notifications
        WHERE json_extract(metadata, '$.{launch_token.METADATA_KEY}') = ?
          AND status != 'archived'
          AND channel NOT IN (SELECT channel FROM session_briefs)
        ORDER BY id LIMIT 1
        """,
        (token,),
    ).fetchone()
    return row["channel"] if row else ""


def _first_lemon_after(
    conn: sqlite3.Connection, tmux_session: str, tmux_window: str, live_before: list[str]
) -> str:
    row = conn.execute(
        f"""
        SELECT channel FROM notifications
        WHERE json_extract(metadata, '$.tmux_session') = ?
          AND CAST(json_extract(metadata, '$.tmux_window') AS TEXT) = ?
          AND status != 'archived'
          AND channel NOT IN ({",".join("?" * len(live_before))})
          AND channel NOT IN (SELECT channel FROM session_briefs)
          AND channel NOT LIKE ? || '%'
        ORDER BY id LIMIT 1
        """,
        (tmux_session, tmux_window, *live_before, marks.PREFIX),
    ).fetchone()
    return row["channel"] if row else ""


def forget_pending(conn: sqlite3.Connection, path: Path) -> None:
    """Stop *path* waiting for a lemon, when the one it was started for is gone."""
    conn.execute("DELETE FROM pending_briefs WHERE path = ?", (str(path),))
    conn.commit()


def claim_pending(conn: sqlite3.Connection) -> None:
    """Hand each waiting brief to its lemon, if that lemon has started.

    Runs before every lookup rather than from the hooks that record sessions, so
    which lemon gets a brief never depends on when someone happened to look.
    A brief attached by channel since it started waiting stops waiting, and so
    does one that has waited `_PENDING_DAYS`.

    Every scout poll and inbox refresh calls this, so it takes the write lock only
    when there is something to write.
    """
    stale = (
        "FROM pending_briefs WHERE requested_at < ? OR EXISTS (SELECT 1 FROM "
        "session_briefs s WHERE s.path = pending_briefs.path "
        "AND s.attached_at > pending_briefs.requested_at)"
    )
    cutoff = (time.time() - _PENDING_DAYS * 86400,)
    if conn.execute(f"SELECT 1 {stale} LIMIT 1", cutoff).fetchone():
        conn.execute(f"DELETE {stale}", cutoff)
        conn.commit()
    pending = conn.execute("SELECT rowid, * FROM pending_briefs").fetchall()
    if not pending or not pending_gate.due(conn, time.time()):
        return

    for row in pending:
        channel = (row["launch_token"] and _first_with_token(conn, row["launch_token"])) or (
            row["tmux_session"]
            and _first_lemon_after(conn, *_where_now(row), json.loads(row["live_before"]))
        )
        if not channel:
            continue

        attach(conn, channel, Path(row["path"]))
        if row["name"] and (newest := db.get_by_channel(conn, channel, unread_only=False)):
            db.update_name(conn, newest.id, row["name"])
        conn.execute("DELETE FROM pending_briefs WHERE rowid = ?", (row["rowid"],))
        conn.commit()


def by_channel(conn: sqlite3.Connection, channels: abc.Iterable[str]) -> dict[str, Path]:
    """The attached brief of each channel that has one."""
    wanted = list(channels)
    rows = conn.execute(
        f"SELECT channel, path FROM session_briefs WHERE channel IN ({','.join('?' * len(wanted))})",
        wanted,
    ).fetchall()
    return {row["channel"]: Path(row["path"]) for row in rows}


def for_rows(conn: sqlite3.Connection, rows: abc.Iterable[db.Notification]) -> dict[str, Path]:
    """The attached brief of each row's channel, after claiming any now due."""
    claim_pending(conn)
    return by_channel(conn, (row.channel for row in rows))


def _attachments(
    conn: sqlite3.Connection, where: str, params: abc.Sequence[str]
) -> list[Attachment]:
    # Each channel's newest notification, as `db.get_by_channel` picks it, in the same query.
    attached = [
        Attachment(
            Path(row["attached_path"]),
            row["attached_channel"],
            (found.metadata.get("tmux_session") or "") if found else "",
            str(found.metadata.get("tmux_window") or "") if found else "",
            found,
            row["attached_since"],
        )
        for row in conn.execute(
            "SELECT s.path AS attached_path, s.channel AS attached_channel, "
            "s.attached_at AS attached_since, n.* FROM session_briefs s "
            "LEFT JOIN notifications n ON n.id = (SELECT id FROM notifications "
            "WHERE channel = s.channel ORDER BY created_at DESC LIMIT 1) "
            f"WHERE {where.format(table='s')} ORDER BY s.attached_at",
            params,
        ).fetchall()
        for found in [db.Notification.from_row(row) if row["id"] is not None else None]
    ]
    pending = [
        Attachment(
            Path(row["path"]),
            "",
            row["tmux_session"],
            row["tmux_window"],
            None,
            requested_at=row["requested_at"],
            pending_window_id=row["tmux_window_id"] or "",
        )
        for row in conn.execute(
            f"SELECT * FROM pending_briefs p WHERE {where.format(table='p')} ORDER BY requested_at",
            params,
        ).fetchall()
    ]
    return [*attached, *pending]


def everything(conn: sqlite3.Connection) -> list[Attachment]:
    """Every attachment, then every pending one."""
    return _attachments(conn, "1", ())


def for_paths(conn: sqlite3.Connection, paths: abc.Iterable[Path]) -> list[Attachment]:
    """`everything`, cut down to the attachments of *paths*."""
    wanted = [str(path) for path in paths]
    return _attachments(conn, f"{{table}}.path IN ({','.join('?' * len(wanted))})", wanted)
