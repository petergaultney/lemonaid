"""Capture toss membership before terminals close, then notify the inbox watcher."""

import os
import sqlite3
import time
from collections import abc
from typing import NamedTuple

from ..audit import events
from ..bookmark import marks
from ..brief import archive, attached
from ..front_end import tmux
from ..inbox import db, ended, teardown_evidence
from ..log import get_logger
from . import archive_scope, ownership, windows

_log = get_logger("places.inbox_cleanup")


class Snapshot(NamedTuple):
    daemon_ids: list[int]
    terminals: list[db.Notification]


def capture(
    session: str, places: abc.Sequence[ownership.Place], closing: abc.Iterable[str]
) -> Snapshot:
    try:
        with db.connect() as conn:
            rows = db.get_active(conn)
    except sqlite3.Error as e:
        _log.warning("could not read the inbox for teardown: %s", e)
        return Snapshot([], [])

    return Snapshot(
        archive_scope.doomed_rows(
            rows,
            [place.directory.resolve() for place in places if place.root.destroy and place.exists],
        ),
        archive_scope.closing_rows(
            rows,
            (tmux.navigation.session_ttys(session) if session else set()) | windows.ttys(closing),
            os.environ.get("TMUX", "").split(",")[0],
        ),
    )


def rows(snapshot: Snapshot) -> list[db.Notification]:
    """The rows *snapshot* names, as they are now."""
    try:
        with db.connect() as conn:
            doomed = [row for row_id in snapshot.daemon_ids if (row := db.get(conn, row_id))]
    except sqlite3.Error as e:
        _log.warning("could not read the inbox for teardown: %s", e)
        doomed = []
    return [*snapshot.terminals, *doomed]


def finish(snapshot: Snapshot) -> None:
    try:
        with db.connect() as conn:
            teardown_evidence.record(
                conn, [row for row in snapshot.terminals if not marks.is_bookmark(row.channel)]
            )
            for row in snapshot.terminals:
                if marks.is_bookmark(row.channel):
                    db.archive(conn, row.id, "place-teardown", cause=ended.TOSSED, by="place toss")
                    events.record("inbox-archive", row.channel, "place toss")
            for row_id in snapshot.daemon_ids:
                db.archive(conn, row_id, "place-teardown", cause=ended.TOSSED, by="place toss")
                if row := db.get(conn, row_id):
                    events.record("inbox-archive", row.channel, "place toss")
    except sqlite3.Error as e:
        _log.warning("could not record torn-down lemons: %s", e)


def archive_briefs(snapshot: Snapshot) -> None:
    """Move the briefs of the lemons a toss ends to the attic, unless another live session holds one."""
    try:
        with db.connect() as conn:
            rows = [
                *snapshot.terminals,
                *(row for row_id in snapshot.daemon_ids if (row := db.get(conn, row_id))),
            ]
            closing = {row.channel for row in rows}
            for path in set(attached.by_channel(conn, closing).values()):
                try:
                    archive.archive(conn, path, time.time(), closing, why="place toss")
                except (OSError, ValueError) as e:
                    _log.info("kept brief %s: %s", path.name, e)
    except sqlite3.Error as e:
        _log.warning("could not archive torn-down lemons' briefs: %s", e)
