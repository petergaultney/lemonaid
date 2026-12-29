"""What the user chose to see here of connected groves: lemons kept, and trees and blocks followed.

Only a choice of what to display, kept on this machine: it is no group membership, graft or task,
and the other grove never hears of it.
"""

import sqlite3
import time
import typing as ty
from collections import abc
from dataclasses import dataclass

Kind = ty.Literal["lemon", "tree", "block"]


@dataclass(frozen=True)
class Selection:
    grove: str  # its `Connection.id`
    kind: Kind
    target: str  # a whole Lemon-ID, or the lasting ID its own grove gives a tree or a block
    label: str  # what it was called when chosen, to name it by once it's gone
    group_uid: str  # the local group it is shown in, or "" for none

    @property
    def id(self) -> str:
        """What a view hands back to remove it, whatever its grove has moved since it was drawn."""
        return f"{self.grove}:{self.kind}:{self.target}"


# The local groups that show something chosen, whether or not its grove answers, so a group with no
# member of its own is still the one its choices name.
GROUPS_IN_USE = "SELECT group_uid FROM remote_selections"


def groups_in_use(conn: sqlite3.Connection) -> set[str]:
    return {row["group_uid"] for row in conn.execute(GROUPS_IN_USE)}


def listed(conn: sqlite3.Connection) -> list[Selection]:
    """The first chosen first."""
    return [
        Selection(row["grove"], row["kind"], row["target"], row["label"], row["group_uid"])
        for row in conn.execute("SELECT * FROM remote_selections ORDER BY added_at, rowid")
    ]


def add(conn: sqlite3.Connection, chosen: abc.Iterable[Selection]) -> None:
    """Show each of *chosen*; one shown already moves to its new group."""
    conn.executemany(
        "INSERT INTO remote_selections (grove, kind, target, label, group_uid, added_at)"
        " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (grove, kind, target) DO UPDATE SET"
        " label = excluded.label, group_uid = excluded.group_uid",
        [(s.grove, s.kind, s.target, s.label, s.group_uid, time.time()) for s in chosen],
    )
    conn.commit()


def remove(conn: sqlite3.Connection, chosen: Selection) -> None:
    conn.execute(
        "DELETE FROM remote_selections WHERE grove = ? AND kind = ? AND target = ?",
        (chosen.grove, chosen.kind, chosen.target),
    )
    conn.commit()


def forget(conn: sqlite3.Connection, grove: str) -> None:
    """Remove all that was chosen of a grove no longer connected."""
    conn.execute("DELETE FROM remote_selections WHERE grove = ?", (grove,))
    conn.commit()
