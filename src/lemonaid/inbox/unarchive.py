"""Tell an archived session that is still running from one that has exited.

The watcher archives on evidence gathered from outside a session, and that
evidence can be wrong. History uses the same two checks the watcher archives
on, a pane on the session's tty and the harness process running there, to
decide whether Enter should switch to a session or resume it.
"""

import json
import os
import sqlite3
import subprocess
import time
from collections import abc

from .. import handlers
from ..front_end.tmux import navigation
from ..handlers import check_pane_exists_by_tty
from ..lemon_watchers import watcher
from ..log import get_logger
from . import db

_log = get_logger("inbox.unarchive")

_PS_TIMEOUT_SECONDS = 2
_LSTART_FORMAT = "%a %b %d %H:%M:%S %Y"


def running(n: db.Notification) -> bool:
    """Whether `n`'s pane and harness process are still on its recorded tty.

    Asked of the tmux server the session was recorded on, and a pane in a tmux
    session younger than the record does not count, since ttys are reused. A
    session that can outlive its tty (a cmux one, which cmux resumes on a new tty
    after a restart) is asked of its backend where it runs now instead.
    """
    harness = watcher.harness_process(n.channel)
    if n.switch_source in handlers.PER_SESSION_SOURCES:
        now = handlers.where_sessions_are(
            [(n.switch_source, {**n.metadata, "channel": n.channel})], fresh=True
        ).get(n.channel)
        return bool(now) and watcher.is_process_running_on_tty(now, harness)

    tty = n.metadata.get("tty")
    if not tty or not n.switch_source:
        return False

    pane = check_pane_exists_by_tty(
        tty, n.switch_source, n.metadata.get("tmux_socket"), n.created_at
    )
    return pane is True and watcher.is_process_running_on_tty(tty, harness)


def restore(conn: sqlite3.Connection, channel: str) -> int:
    """Make every archived row on `channel` unread, and its newest row newest on its tty.

    The watcher keeps only the newest session on a tty and archives the rest, so
    a restored session keeping its old age would be archived again on the next
    tick by whatever displaced it. Only the highest-id row moves, since that is
    the row the inbox shows, and `db.add` updates whichever row is newest by
    `created_at`. Returns rows changed.
    """
    cursor = conn.execute(
        """
        UPDATE notifications SET status = 'unread', read_at = NULL,
            created_at = CASE
                WHEN id = (SELECT MAX(id) FROM notifications WHERE channel = ?) THEN ?
                ELSE created_at
            END
        WHERE channel = ? AND status = 'archived'
        """,
        (channel, time.time(), channel),
    )
    conn.commit()
    return cursor.rowcount


def moved(
    conn: sqlite3.Connection,
    channel: str,
    tty: str,
    socket: str | None,
    location: navigation.PaneLocation | None,
) -> None:
    """Record that `channel` now runs on `tty` of the tmux server at `socket`,
    after a resume put it in a new pane.

    Codex reports its tty only when a turn ends, so until then the watcher would
    judge a resumed session by its dead pane and archive it again. Without a
    `location` the old tmux session identity is dropped rather than kept, since
    the watcher archives a row whose pane sits in a session other than the
    recorded one.
    """
    row = conn.execute(
        "SELECT id, metadata FROM notifications WHERE channel = ? ORDER BY id DESC LIMIT 1",
        (channel,),
    ).fetchone()
    if row is None:
        return

    metadata = {**json.loads(row["metadata"] or "{}"), "tty": tty, "tmux_socket": socket}
    for key in ("tmux_session", "tmux_window", "tmux_session_order", "tmux_pane_identity"):
        metadata.pop(key, None)
    if socket is None:
        metadata.pop("tmux_socket")
    if location is not None:
        metadata["tmux_session"] = location.session
        metadata["tmux_window"] = location.window
        if location.session_order:
            metadata["tmux_session_order"] = list(location.session_order)
    conn.execute(
        "UPDATE notifications SET metadata = ? WHERE id = ?", (json.dumps(metadata), row["id"])
    )
    conn.commit()


def _started_by(tty: str, harness: str, at: float) -> bool:
    """Whether a *harness* process on *tty* started no later than *at*; False if `ps` can't say."""
    try:
        result = subprocess.run(
            ["ps", "-t", tty.removeprefix("/dev/"), "-o", "lstart=,args="],
            capture_output=True,
            text=True,
            timeout=_PS_TIMEOUT_SECONDS,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        _log.warning("could not list the processes on %s: %s", tty, e)
        return False

    for line in result.stdout.splitlines():
        fields = line.split(maxsplit=5)  # lstart is five words: "Sun Oct 11 15:53:02 2026"
        if len(fields) < 6 or not watcher.is_harness(fields[5], harness):
            continue
        try:
            started = time.mktime(time.strptime(" ".join(fields[:5]), _LSTART_FORMAT))
        except ValueError:
            continue
        if started <= at:
            return True

    return False


def restore_focused(conn: sqlite3.Connection, ttys: abc.Iterable[str]) -> list[str]:
    """Bring back, as read, each session on `ttys` that was archived while still running there.

    Only when the newest row recorded on the tty is archived, so a session the
    inbox already shows there is never displaced. Returns the channels restored.
    """
    restored = []
    for tty in ttys:
        row = conn.execute(
            "SELECT * FROM notifications WHERE json_extract(metadata, '$.tty') = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (tty,),
        ).fetchone()
        if row is None or row["status"] != "archived":
            continue

        n = db.Notification.from_row(row)
        if not running(n):
            continue

        # ttys are reused: a lemon that started after this row's last notification
        # is a new one in the same terminal, not this session still running.
        if not _started_by(n.metadata["tty"], watcher.harness_process(n.channel), n.created_at):
            continue

        restore(conn, n.channel)
        conn.execute(
            "UPDATE notifications SET status = 'read', read_at = ? "
            "WHERE channel = ? AND status = 'unread'",
            (time.time(), n.channel),
        )
        conn.commit()
        restored.append(n.channel)
    return restored
