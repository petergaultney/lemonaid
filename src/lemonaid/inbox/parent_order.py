"""Parent precedence within one group's visible rows."""

import sqlite3
from collections import abc

from . import db


def channels(conn: sqlite3.Connection) -> dict[str, str]:
    """Each attached lemon's channel to its nearest attached ancestor's, through the same stable
    parent links `brief children` uses. An ancestor with no attached brief, such as an archived
    one, is passed over; a lemon attached on several channels answers on its latest.
    """
    attached: dict[str, list[str]] = {}
    for row in conn.execute(
        "SELECT i.lemon_id, b.channel FROM lemon_identities i"
        " JOIN session_briefs b ON b.path = i.path ORDER BY b.attached_at, b.channel"
    ):
        attached.setdefault(row["lemon_id"], []).append(row["channel"])
    up = {row["lemon_id"]: row["parent_id"] for row in conn.execute("SELECT * FROM lemon_parents")}

    def nearest(lemon_id: str) -> str:
        seen = {lemon_id}
        while (lemon_id := up.get(lemon_id, "")) and lemon_id not in seen:
            if lemon_id in attached:
                return attached[lemon_id][-1]

            seen.add(lemon_id)
        return ""

    return {
        child: parent
        for lemon_id, children in attached.items()
        if (parent := nearest(lemon_id))
        for child in children
    }


def counts(children: abc.Iterable[str], parents: abc.Mapping[str, str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for child in set(children):
        parent = parents.get(child, "")
        if parent and parent != child:
            found[parent] = found.get(parent, 0) + 1
    return found


def ordered(
    rows: abc.Sequence[db.Notification], parents: abc.Mapping[str, str]
) -> list[db.Notification]:
    """Promote visible ancestors before their first child, keeping siblings in input order."""
    by_channel = {n.channel: n for n in rows}
    dependencies: dict[str, list[str]] = {}
    previous: dict[str, str] = {}
    for row in rows:
        parent = parents.get(row.channel, "")
        if parent in by_channel and parent != row.channel:
            dependencies[row.channel] = [parent]
            if parent in previous:
                dependencies[row.channel].append(previous[parent])
            previous[parent] = row.channel

    result = []
    visited: set[str] = set()
    for row in rows:
        stack = [(row.channel, False)]
        while stack:
            channel, emit = stack.pop()
            if emit:
                result.append(by_channel[channel])
            elif channel not in visited:
                visited.add(channel)  # Cycles terminate without drawing a row twice.
                stack.append((channel, True))
                stack.extend((p, False) for p in reversed(dependencies.get(channel, ())))
    return result
