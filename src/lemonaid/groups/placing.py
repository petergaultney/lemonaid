"""Put lemons in a group as one all-or-nothing change.

Each function holds the database's write lock from its first read to its
commit, so a failure leaves every membership as it was and a concurrent
command can't act on a membership this one is about to change.
"""

import contextlib
import dataclasses
import sqlite3
from collections import abc

from . import store


@dataclasses.dataclass(frozen=True)
class Placed:
    group: store.Group
    added: list[str]  # lemons that weren't members already
    left: dict[str, list[str]]  # for each lemon, the names of the groups it left


@contextlib.contextmanager
def _write_locked(conn: sqlite3.Connection) -> abc.Iterator[None]:
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise

    conn.commit()


def _elsewhere(
    conn: sqlite3.Connection, group_id: int, lemon_ids: abc.Iterable[str]
) -> dict[str, list[store.Group]]:
    return {
        lemon_id: others
        for lemon_id in lemon_ids
        if (others := [g for g in store.groups_of(conn, lemon_id) if g.group_id != group_id])
    }


def join(
    conn: sqlite3.Connection, name: str, lemon_ids: abc.Iterable[str], *, make: bool
) -> Placed:
    """Move each lemon into the group *name*, made first if *make*, out of all its others.

    Raises LookupError for a missing group, GroupError for a bad or taken name.
    """
    lemons = list(dict.fromkeys(lemon_ids))
    with _write_locked(conn):
        group = store.create(conn, name, commit=False) if make else store.find(conn, name)
        left: dict[str, list[str]] = {}
        for lemon_id, others in _elsewhere(conn, group.group_id, lemons).items():
            for other in others:
                store.remove(conn, other, [lemon_id], commit=False)

            left[lemon_id] = [other.name for other in others]

        added = store.add(conn, group, lemons, commit=False)
        placed = Placed(store.find(conn, group.name), added, left)

    return placed


def add(conn: sqlite3.Connection, name: str, lemon_ids: abc.Iterable[str], *, also: bool) -> Placed:
    """Put each lemon in the group *name*, keeping its others.

    Without *also*, raises GroupError, changing nothing, if a lemon is in another group.
    """
    lemons = list(dict.fromkeys(lemon_ids))
    with _write_locked(conn):
        group = store.find(conn, name)
        elsewhere = {} if also else _elsewhere(conn, group.group_id, lemons)
        if elsewhere:
            raise store.GroupError(
                "Already in other groups: "
                + "; ".join(
                    f"{lemon_id} ({', '.join(g.name for g in others)})"
                    for lemon_id, others in elsewhere.items()
                )
                + f'. `group join "{group.name}"` moves them; `group add --also` keeps both.'
            )

        added = store.add(conn, group, lemons, commit=False)
        placed = Placed(store.find(conn, group.name), added, {})

    return placed
