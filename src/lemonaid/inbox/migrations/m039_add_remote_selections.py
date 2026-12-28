"""Which lemons of connected groves this machine shows beside its own, and in which group."""

import sqlite3

VERSION = 39
DESCRIPTION = "Add remote_selections table"


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS remote_selections"
        " (grove TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('lemon', 'tree', 'block')),"
        " target TEXT NOT NULL, label TEXT NOT NULL, group_uid TEXT NOT NULL,"
        " added_at REAL NOT NULL, PRIMARY KEY (grove, kind, target))"
    )
