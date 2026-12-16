"""SQLite's write-ahead log, where readers and a writer never wait for each other.

The mode is a property of the database file: one process switches it, and every later connection
uses it.
"""

import sqlite3

_FIXED = ((3, 44, 6), (3, 50, 7), (3, 51, 3))
SAFE = "SQLite 3.51.3 or later, or the fixed 3.50.7 or 3.44.6"


def can_corrupt(version: tuple[int, int, int]) -> bool:
    """Whether SQLite *version* has the bug that can, rarely, corrupt a database in write-ahead
    mode when two connections write at once (https://sqlite.org/wal.html#walresetbug)."""
    return version < _FIXED[-1] and not any(
        version[:2] == fixed[:2] and version >= fixed for fixed in _FIXED
    )


def is_on(conn: sqlite3.Connection) -> bool:
    return conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def switch(conn: sqlite3.Connection, on: bool) -> None:
    """Raises sqlite3.OperationalError when another connection is in the way: to switch on, one
    still reading or writing after *conn*'s timeout; to switch off, any at all."""
    wanted = "wal" if on else "delete"
    mode = conn.execute(f"PRAGMA journal_mode = {wanted}").fetchone()[0]
    if mode != wanted:
        raise sqlite3.OperationalError(f"SQLite kept the database in {mode} mode")
