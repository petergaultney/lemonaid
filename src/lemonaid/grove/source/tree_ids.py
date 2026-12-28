"""An ID for each tree that outlasts its name, so another machine can follow the tree.

A tree is its lemons, not its terminal's name: it keeps its ID through a rename, or while any
lemon it had remains, and a name taken over by other lemons is another tree.
"""

import dataclasses
import json
import sqlite3
import time
import uuid
from collections import abc

from ...inbox import db
from ..model import Tree
from ..tui.frame import Grove

_KEPT_SECONDS = 90 * 86400.0  # how long a tree with no live lemon can still come back as itself
_RESAVE_SECONDS = 86400.0  # an unchanged tree is written this often, to stay kept


@dataclasses.dataclass(frozen=True)
class Known:
    uid: str
    tree: str  # its key when last seen
    lemons: frozenset[tuple[str, str]]  # each one's channel and Lemon-ID, or "" without a brief


def _lemons(tree: Tree) -> frozenset[tuple[str, str]]:
    return frozenset((lemon.channel, lemon.lemon_id) for lemon in tree.lemons)


def _shared(was: abc.Iterable[tuple[str, str]], here: abc.Iterable[tuple[str, str]]) -> int:
    """How many of *here* are lemons that *was* had: by Lemon-ID, or by channel when one of the
    two was seen without a brief."""
    before = list(was)
    return sum(
        any(id == old_id if id and old_id else channel == old for old, old_id in before)
        for channel, id in here
    )


Place = tuple[str, str]  # a tree's block and key: one terminal can have a tree in two blocks


def assign(
    known: abc.Iterable[Known],
    trees: abc.Mapping[Place, Tree],
    new_uid: abc.Callable[[], str] = lambda: uuid.uuid4().hex,
) -> dict[Place, Known]:
    """Each of *trees* as the known tree it shares most lemons with, else as a new one. When a
    tree has split evenly, the part under its old name stays it."""
    lemons = {place: _lemons(tree) for place, tree in trees.items()}
    claims = sorted(
        (-shared, k.tree != place[1], k.uid, place)
        for k in known
        for place, here in lemons.items()
        if (shared := _shared(k.lemons, here))
    )
    found: dict[Place, str] = {}
    for _, _, uid, place in claims:
        if place not in found and uid not in found.values():
            found[place] = uid
    return {
        place: Known(found.get(place) or new_uid(), place[1], here)
        for place, here in lemons.items()
    }


def _recorded(conn: sqlite3.Connection) -> dict[Known, float]:
    return {
        Known(row["uid"], row["tree"], frozenset(map(tuple, json.loads(row["lemons"])))): row[
            "seen_at"
        ]
        for row in conn.execute("SELECT * FROM tree_ids")
    }


def _due(
    assigned: abc.Iterable[Known], recorded: abc.Mapping[Known, float], now: float
) -> list[Known]:
    return [k for k in assigned if now - recorded.get(k, 0.0) > _RESAVE_SECONDS]


def _record(
    conn: sqlite3.Connection, trees: abc.Mapping[Place, Tree], now: float
) -> dict[Place, Known]:
    recorded = _recorded(conn)
    assigned = assign(recorded, trees)
    if not _due(assigned.values(), recorded, now):
        return assigned

    conn.execute("BEGIN IMMEDIATE")  # another reload may have named the same new tree meanwhile
    with conn:
        recorded = _recorded(conn)
        assigned = assign(recorded, trees)
        conn.executemany(
            "INSERT OR REPLACE INTO tree_ids (uid, tree, lemons, seen_at) VALUES (?, ?, ?, ?)",
            [
                (k.uid, k.tree, json.dumps(sorted(k.lemons)), now)
                for k in _due(assigned.values(), recorded, now)
            ],
        )
        conn.execute("DELETE FROM tree_ids WHERE seen_at < ?", (now - _KEPT_SECONDS,))
    return assigned


def identified(grove: Grove, now: float | None = None) -> Grove:
    """*grove* with each tree's lasting ID, recording the trees that changed."""
    with db.connect() as conn:
        assigned = _record(
            conn,
            {(block.name, tree.key): tree for block in grove.blocks for tree in block.trees},
            time.time() if now is None else now,
        )
    return dataclasses.replace(
        grove,
        blocks=tuple(
            dataclasses.replace(
                block,
                trees=tuple(
                    dataclasses.replace(tree, uid=assigned[(block.name, tree.key)].uid)
                    for tree in block.trees
                ),
            )
            for block in grove.blocks
        ),
    )
