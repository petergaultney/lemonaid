"""Running sessions that held the brief of a lemon a toss ends, before that lemon did.

A toss leaves them running: one may be a conversation the user still works in. It names
them, since their brief goes to the attic and nothing else would point at them.
"""

import sqlite3
import typing as ty
from pathlib import Path

from ..brief import attached, former, identity
from ..inbox import db
from ..launch.end import done
from ..log import get_logger
from . import inbox_cleanup, target

_log = get_logger("places.former_lemons")


class Former(ty.NamedTuple):
    channel: str
    name: str
    session: str  # its tmux session, "" for none
    lemon_id: str  # of the brief it held


def find(doomed: target.TossTarget) -> list[Former]:
    snapshot = inbox_cleanup.capture(doomed.session, doomed.places, doomed.closing)
    closing = {row.channel for row in inbox_cleanup.rows(snapshot)}
    try:
        with db.connect() as conn:
            paths = {str(path) for path in attached.by_channel(conn, closing).values()}
            return [
                Former(
                    channel,
                    row.name or channel,
                    str(row.metadata.get("tmux_session") or ""),
                    identity.recorded(conn, Path(path)) or Path(path).stem,
                )
                for channel, path in former.of(conn, paths)
                if channel not in closing
                and (row := db.get_by_channel(conn, channel, unread_only=False))
                and done.running(row)
            ]
    except sqlite3.Error as e:
        _log.warning("could not look for former holders of the tossed briefs: %s", e)
        return []


def lines(found: list[Former]) -> list[str]:
    return [
        f"{one.name} ({one.channel}) "
        + (f"in session {one.session!r}" if one.session else "outside tmux")
        + f" held {one.lemon_id}'s brief before and is still running; the toss leaves it"
        for one in found
    ]
