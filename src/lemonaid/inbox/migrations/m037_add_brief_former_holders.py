"""The sessions a brief was taken from, so a toss can name one that still runs."""

import sqlite3

VERSION = 37
DESCRIPTION = "Add brief_former_holders table"


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS brief_former_holders"
        " (channel TEXT PRIMARY KEY, path TEXT NOT NULL)"
    )
