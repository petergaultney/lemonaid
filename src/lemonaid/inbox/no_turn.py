"""A message a lemon's harness accepted and started no turn for, kept on the lemon's row by
whatever watches that harness. It stops counting once the lemon is in a turn, or a turn has
started or ended since the message.
"""

import json
import sqlite3

from . import db

_KEY = "no_turn"


def record(conn: sqlite3.Connection, channel: str, at: float, why: str) -> int:
    cursor = conn.execute(
        "UPDATE notifications SET metadata = json_set(coalesce(metadata, '{}'), '$.no_turn', json(?))"
        " WHERE channel = ?",
        (json.dumps({"at": at, "why": why}), channel),
    )
    conn.commit()
    return cursor.rowcount


def recorded_at(row: db.Notification) -> float:
    return float((row.metadata.get(_KEY) or {}).get("at") or 0)


def reason(row: db.Notification) -> str:
    """Why *row*'s lemon will not read a message it was sent, or "" while nothing says so."""
    at = recorded_at(row)
    if not at or row.turn_at is not None:
        return ""

    since = max(
        float(row.metadata.get("turn_started_at") or 0),
        float(row.metadata.get("turn_ended_at") or 0),
    )
    return "" if since >= at else str(row.metadata[_KEY].get("why") or "")
