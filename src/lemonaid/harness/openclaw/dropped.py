"""Messages OpenClaw accepted for a lemon without starting a turn for them, recorded on the
lemon's row (`inbox.no_turn`).

The inbox's turn times only suggest a drop: the observer may have missed a turn, or never seen
one for a conversation it just found. A drop is recorded only once the conversation itself still
ends with the user's message.
"""

import sqlite3
import time
import typing as ty
from collections import abc

from ...inbox import db, no_turn
from ...log import get_logger
from . import sessions

_log = get_logger("openclaw.dropped")

GRACE_SECONDS = 90.0  # a turn starts within seconds of its message; the observer looks each minute
_SLACK_MS = 5_000  # the gateway can record a message a moment after its turn starts
_USER = "user"


class Dropped(ty.NamedTuple):
    session_key: str
    at_ms: int  # when the message arrived


def _last_turn_ms(metadata: abc.Mapping[str, ty.Any]) -> int:
    """A message that arrives during a turn joins that turn instead of starting its own."""
    return int(
        1000
        * max(
            float(metadata.get("turn_started_at") or 0), float(metadata.get("turn_ended_at") or 0)
        )
    )


def find(
    found: abc.Mapping[str, sessions.Session],
    last_turn_ms: abc.Mapping[str, int],
    now_ms: int,
) -> list[Dropped]:
    """Suspected drops among the lemons, the session keys of *last_turn_ms*."""
    return [
        Dropped(key, session.interacted_ms)
        for key, turn_ms in last_turn_ms.items()
        if (session := found.get(key))
        and session.interacted_ms
        and session.status != "running"
        and session.interacted_ms > turn_ms + _SLACK_MS
        and now_ms - session.interacted_ms >= GRACE_SECONDS * 1000
    ]


def _lemons(conn: sqlite3.Connection) -> dict[str, db.Notification]:
    return {key: row for row in db.get_active(conn) if (key := sessions.session_key(row.channel))}


def _unanswered(key: str, newest_role: abc.Callable[[str], str]) -> bool:
    try:
        return newest_role(key) == _USER
    except OSError as error:
        _log.warning("can't read %s's conversation to confirm a dropped message: %s", key, error)
        return False


def _why(at_ms: int) -> str:
    return (
        f"OpenClaw accepted a message at {time.strftime('%H:%M', time.localtime(at_ms / 1000))}"
        " and started no turn for it"
    )


def record(
    found: abc.Mapping[str, sessions.Session],
    now_ms: int,
    newest_role: abc.Callable[[str], str],
) -> list[Dropped]:
    """Record each new drop, and return those. *newest_role* gives the role of a session's newest
    message (`conversation.openclaw.newest_role`)."""
    with db.connect() as conn:
        lemons = _lemons(conn)
        new = [
            each
            for each in find(
                found, {key: _last_turn_ms(row.metadata) for key, row in lemons.items()}, now_ms
            )
            if no_turn.recorded_at(lemons[each.session_key]) != each.at_ms / 1000
            and _unanswered(each.session_key, newest_role)
        ]
        for each in new:
            _log.warning("%s: a message at %d started no turn", each.session_key, each.at_ms)
            no_turn.record(
                conn, sessions.channel(each.session_key), each.at_ms / 1000, _why(each.at_ms)
            )
    return new
