"""The other groves' lemons that `selections` puts among this grove's own."""

import typing as ty
from collections import abc
from dataclasses import dataclass

from ..grove.model import Block, Lemon, Tree
from .find import Found
from .selections import Kind, Selection
from .snapshots import Remote

_FIRST: tuple[Kind, ...] = ("lemon", "tree", "block")  # the narrowest choice places a lemon


@dataclass(frozen=True)
class Embedded:
    found: Found
    by: Selection  # what shows it, and so where, and what removing it removes

    @property
    def counts(self) -> bool:
        """Whether it counts toward this grove's attention: not while its state may be old."""
        return not self.found.remote.problem


class Resolved(ty.NamedTuple):
    shown: tuple[Embedded, ...]
    gone: tuple[Selection, ...]  # what its grove, still connected, no longer has


def _identity(kind: Kind, block: Block, tree: Tree, lemon: Lemon) -> str:
    return {"lemon": lemon.lemon_id, "tree": tree.uid, "block": block.uid}[kind]


def of_lemon(found: Found, kind: Kind, group_uid: str) -> Selection | None:
    """The choice to keep *found*, or follow its tree or block; None when its grove gives that no
    lasting ID, as for a lemon without a brief, or a stand from before trees and blocks had one."""
    target = _identity(kind, found.block, found.tree, found.lemon)
    if not target:
        return None

    label = {"lemon": found.name, "tree": found.tree.label, "block": found.block.title}[kind]
    return Selection(found.remote.connection.id, kind, target, label, group_uid)


def resolve(remotes: abc.Iterable[Remote], chosen: abc.Iterable[Selection]) -> Resolved:
    """Each chosen lemon once, however many choices include it, placed by the narrowest. One that
    left what is followed is no longer shown unless another choice includes it, but losing the
    connection is no departure: a grove's last snapshot stands until it answers again."""
    wanted = {(s.grove, s.kind, s.target): s for s in chosen}
    shown: list[Embedded] = []
    met: set[tuple[str, Kind, str]] = set()
    known: set[str] = set()
    for remote in remotes:
        id = remote.connection.id
        known.add(id)
        for block in remote.grove.blocks:
            for tree in block.trees:
                for lemon in tree.lemons:
                    keys = [(id, kind, _identity(kind, block, tree, lemon)) for kind in _FIRST]
                    including = [wanted[key] for key in keys if key in wanted]
                    met.update(key for key in keys if key in wanted)
                    if including and not lemon.bookmark:
                        shown.append(Embedded(Found(remote, block, tree, lemon), including[0]))
    return Resolved(
        tuple(shown), tuple(s for key, s in wanted.items() if s.grove in known and key not in met)
    )
