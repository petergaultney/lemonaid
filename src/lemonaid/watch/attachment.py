"""Whether a waiter's brief is still attached to the lemon it serves."""

import contextlib
import functools
import os
import sqlite3
from collections import abc
from pathlib import Path

from ..brief import attached
from ..inbox import db


def _holds(
    conn: sqlite3.Connection, path: Path, channel: str, harness_alive: abc.Callable[[], bool]
) -> bool:
    session = db.get_by_channel(conn, channel, unread_only=False)
    return attached.by_channel(conn, [channel]).get(channel) == path and (
        session is None or not session.is_archived or harness_alive()
    )


def holds(path: Path, channel: str, harness_alive: abc.Callable[[], bool]) -> bool:
    """An archived inbox row ends the watch unless the lemon's harness is known to run.

    The inbox archives a row when the lemon's process exits, and a resumed lemon's row
    stays archived until its first turn ends.
    """
    with db.connect() as conn:
        return _holds(conn, path, channel, harness_alive)


@contextlib.contextmanager
def checker(
    path: Path, channel: str, harness_alive: abc.Callable[[], bool], *, polling: bool
) -> abc.Iterator[abc.Callable[[], bool]]:
    """Timer scouts query twice a second. Reuse their connection while the DB file lasts."""
    fresh = functools.partial(holds, path, channel, harness_alive)
    if not polling:
        yield fresh
        return

    database = db.get_db_path()
    opened = database.stat()
    with db.connect(database) as conn:

        def check() -> bool:
            if not os.path.samestat(opened, database.stat()):
                return fresh()

            return _holds(conn, path, channel, harness_alive)

        yield check
