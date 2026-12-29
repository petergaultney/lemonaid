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
from ...log import get_logger
from ..model import Tree
from ..tui.frame import Grove

_log = get_logger("grove.tree_ids")
_KEPT_SECONDS = 90 * 86400.0  # how long a tree with no live lemon can still come back as itself
_RESAVE_SECONDS = 86400.0  # an unchanged tree is written this often, to stay kept


@dataclasses.dataclass(frozen=True)
class Known:
    uid: str
    tree: str  # its key when last seen
    lemons: frozenset[tuple[str, str]]  # each one's channel and Lemon-ID, or "" without a brief


def _lemons(tree: Tree) -> frozenset[tuple[str, str]]:
    """The lemons *tree* is known by: its own, else it would become the tree that lemons grafted onto
    it came from. A block's part of a tree can be grafted lemons alone, so it is known by those."""
    own = [lemon for lemon in tree.lemons if not lemon.grafted_onto]
    return frozenset((lemon.channel, lemon.lemon_id) for lemon in own or tree.lemons)


def _names(lemons: abc.Iterable[tuple[str, str]]) -> set[str]:
    return {name for lemon in lemons for name in lemon if name}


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
    tree has split evenly, the part under its old name stays it. The first of *known* wins a tie."""
    known = list(known)
    having: dict[str, set[int]] = {}  # by a lemon's channel or Lemon-ID, as most share none
    for n, k in enumerate(known):
        for name in _names(k.lemons):
            having.setdefault(name, set()).add(n)
    lemons = {place: _lemons(tree) for place, tree in trees.items()}
    claims = sorted(
        (-shared, k.tree != place[1], n, k.uid, place)
        for place, here in lemons.items()
        for n in set().union(*(having.get(name, ()) for name in _names(here)))
        for k in (known[n],)
        if (shared := _shared(k.lemons, here))
    )
    found: dict[Place, str] = {}
    for _, _, _, uid, place in claims:
        if place not in found and uid not in found.values():
            found[place] = uid
    return {
        place: Known(found.get(place) or new_uid(), place[1], here)
        for place, here in lemons.items()
    }


def _recorded(conn: sqlite3.Connection) -> dict[Known, float]:
    """The latest first: a lemon that changed trees is in the ended one's record too."""
    return {
        Known(row["uid"], row["tree"], frozenset(map(tuple, json.loads(row["lemons"])))): row[
            "seen_at"
        ]
        for row in conn.execute("SELECT * FROM tree_ids ORDER BY seen_at DESC, uid")
    }


def _due(
    assigned: abc.Iterable[Known], recorded: abc.Mapping[Known, float], now: float
) -> list[Known]:
    return [k for k in assigned if now - recorded.get(k, 0.0) > _RESAVE_SECONDS]


def _record(
    conn: sqlite3.Connection, trees: abc.Mapping[Place, Tree], now: float
) -> dict[Place, str]:
    recorded = _recorded(conn)
    assigned = assign(recorded, trees)
    if _due(assigned.values(), recorded, now):
        conn.execute("BEGIN IMMEDIATE")  # another reload may have named the same tree meanwhile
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
    return {place: known.uid for place, known in assigned.items()}


def identified(grove: Grove, now: float | None = None) -> Grove:
    """*grove* with each tree's lasting ID, recording the trees that changed. If that fails, no
    tree has an ID, so a machine that follows some keeps its last copy (`snapshots.keep`): an ID
    not recorded could be another tree's by the next load."""
    trees = {(block.name, tree.key): tree for block in grove.blocks for tree in block.trees}
    try:
        with db.connect() as conn:
            ids = _record(conn, trees, time.time() if now is None else now)
    except sqlite3.Error as error:
        _log.warning("can't record the trees' IDs, so other groves can't follow them: %s", error)
        ids = dict.fromkeys(trees, "")

    return dataclasses.replace(
        grove,
        blocks=tuple(
            dataclasses.replace(
                block,
                trees=tuple(
                    dataclasses.replace(tree, uid=ids[(block.name, tree.key)])
                    for tree in block.trees
                ),
            )
            for block in grove.blocks
        ),
    )
