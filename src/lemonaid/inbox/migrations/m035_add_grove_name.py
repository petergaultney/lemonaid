"""The grove's own name and color (`grove_name.py`): at most one row."""

import sqlite3

VERSION = 35
DESCRIPTION = "Add grove_name table"


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS grove_name (name TEXT NOT NULL, color TEXT NOT NULL)")
