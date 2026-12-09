"""Which bookmarks' terminals are gone, and archiving them.

A tmux bookmark records its pane and its server's pid, so a pane closed by hand
or with its place, and every pane of a server that restarted, read as gone. When tmux or
cmux can't be asked, a bookmark is kept: it is checked again on the next sweep.
"""

import sqlite3
from collections import abc

from ..audit import events
from ..front_end import cmux
from ..front_end.tmux import adapter
from ..inbox import db, ended
from . import marks


def _tmux_gone(rows: abc.Sequence[db.Notification]) -> abc.Iterator[db.Notification]:
    for each, closed in zip(rows, adapter.closed([each.metadata for each in rows]), strict=True):
        if closed:
            yield each


def _cmux_gone(rows: abc.Sequence[db.Notification]) -> abc.Iterator[db.Notification]:
    for each in rows:
        try:
            surface = cmux.navigation.locate(each.metadata, lambda _metadata, _tty: True)
        except cmux.navigation.CmuxUnavailable:
            return

        if surface is None:
            yield each


def gone(rows: abc.Iterable[db.Notification]) -> list[db.Notification]:
    """The bookmarks among *rows* whose pane or surface no longer exists."""
    bookmarks = [each for each in rows if marks.is_bookmark(each.channel)]
    return [
        *_tmux_gone([each for each in bookmarks if each.switch_source == "tmux"]),
        *_cmux_gone([each for each in bookmarks if each.switch_source == "cmux"]),
    ]


def sweep(conn: sqlite3.Connection, by: str) -> list[str]:
    """Archive every bookmark whose terminal is gone, snoozed ones too; returns their channels."""
    swept = [each.channel for each in gone([*db.get_active(conn), *db.get_snoozed(conn)])]
    for channel in swept:
        db.archive_channel(conn, channel, "terminal closed", cause=ended.PANE_CLOSED, by=by)
        events.record("inbox-archive", channel, "bookmarked terminal closed", by=by)

    return swept
