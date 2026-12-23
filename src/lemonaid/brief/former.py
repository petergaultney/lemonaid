"""Which sessions held a brief before another took it, and have held none since.

Attaching a brief to a new session leaves the old one running, with no brief, place or
link to the work. Nothing else records that the two were ever the same lemon.
"""

import sqlite3
from collections import abc


def took_over(conn: sqlite3.Connection, channel: str, previous: str, path: str) -> None:
    """*channel* now holds *path*, taken from *previous*, or from nobody when "". Commits nothing."""
    conn.execute("DELETE FROM brief_former_holders WHERE channel = ?", (channel,))
    if previous:
        conn.execute(
            "INSERT OR REPLACE INTO brief_former_holders (channel, path) VALUES (?, ?)",
            (previous, path),
        )


def of(conn: sqlite3.Connection, paths: abc.Collection[str]) -> list[tuple[str, str]]:
    return [
        (row["channel"], row["path"])
        for row in conn.execute(
            "SELECT channel, path FROM brief_former_holders"
            f" WHERE path IN ({','.join('?' * len(paths))}) ORDER BY channel",
            list(paths),
        )
    ]
