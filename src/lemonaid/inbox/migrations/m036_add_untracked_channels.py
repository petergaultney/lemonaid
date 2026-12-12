"""Channels marked untracked (`untracked.py`): lemonaid never records them again."""

import sqlite3

VERSION = 36
DESCRIPTION = "Add untracked_channels table"


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS untracked_channels (channel TEXT PRIMARY KEY)")
