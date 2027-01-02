"""Keep the model and effort a handoff asked for, so its later steps start the same line."""

import sqlite3

VERSION = 40
DESCRIPTION = "Add brief_handoffs.model and effort"


def migrate(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(brief_handoffs)")}
    for name in ("model", "effort"):
        if name not in columns:
            conn.execute(f"ALTER TABLE brief_handoffs ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
