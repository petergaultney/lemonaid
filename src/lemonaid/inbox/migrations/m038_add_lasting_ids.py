"""IDs another machine can follow a group or a tree by.

`group_id` won't do: SQLite gives a deleted group's number to the next one made.
"""

import sqlite3

VERSION = 38
DESCRIPTION = "Add lasting IDs for groups and trees"


def migrate(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(lemon_groups)")}
    if columns and "uid" not in columns:
        conn.execute("ALTER TABLE lemon_groups ADD COLUMN uid TEXT NOT NULL DEFAULT ''")
    if columns:
        conn.execute("UPDATE lemon_groups SET uid = lower(hex(randomblob(16))) WHERE uid = ''")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS tree_ids"
        " (uid TEXT PRIMARY KEY, tree TEXT NOT NULL, lemons TEXT NOT NULL, seen_at REAL NOT NULL)"
    )
