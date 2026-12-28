"""The other groves' lemons that `selections` puts among this grove's own."""

import sqlite3
import typing as ty
from collections import abc
from dataclasses import dataclass

from rich.text import Text

from ..grove.draw import colors
from ..grove.model import Block, Lemon, Tree
from . import opening, selections, snapshots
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

    @property
    def channel(self) -> str:
        return opening.channel(self.found.remote.connection.id, self.found.lemon.channel)

    @property
    def id(self) -> str:
        return self.channel

    @property
    def said(self) -> str:
        return self.found.said

    def line(self, key: str = "") -> Text:
        return self.found.line(key)


@dataclass(frozen=True)
class Gone:
    """What was chosen of a grove that answers but no longer has it."""

    remote: Remote
    by: Selection

    @property
    def channel(self) -> str:
        return opening.gone_channel(self.by.grove, self.by.kind, self.by.target)

    @property
    def id(self) -> str:
        return self.channel

    @property
    def said(self) -> str:
        return f"the {self.by.kind} {self.by.label} is gone from {self.remote.name}"

    def line(self, key: str = "") -> Text:
        return Text.assemble(
            (self.remote.name, "bold"),
            "  ",
            (f"{key:<5}", colors.MUTED),
            (f"the {self.by.kind} {self.by.label} is gone", colors.ALERT),
        )


class Resolved(ty.NamedTuple):
    shown: tuple[Embedded, ...]
    gone: tuple[Gone, ...]


def _identity(kind: Kind, block: Block, tree: Tree, lemon: Lemon) -> str:
    return {"lemon": lemon.lemon_id, "tree": tree.uid, "block": block.uid}[kind]


def of_lemon(found: Found, kind: Kind, group_uid: str) -> Selection | None:
    """The choice to keep *found*, or follow its tree or block; None when its grove gives that no
    lasting ID, as for a lemon without a brief, or a stand from before trees and blocks had one."""
    target = _identity(kind, found.block, found.tree, found.lemon)
    if not target or found.lemon.grove:  # one of a third grove's is that grove's to show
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
    known: dict[str, Remote] = {}
    for remote in remotes:
        id = remote.connection.id
        known[id] = remote
        for block in remote.grove.blocks:
            for tree in block.trees:
                for lemon in tree.lemons:
                    keys = [(id, kind, _identity(kind, block, tree, lemon)) for kind in _FIRST]
                    including = [wanted[key] for key in keys if key in wanted]
                    met.update(key for key in keys if key in wanted)
                    if including and not (lemon.bookmark or lemon.grove):
                        shown.append(Embedded(Found(remote, block, tree, lemon), including[0]))
    return Resolved(
        tuple(shown),
        tuple(
            Gone(known[s.grove], s)
            for key, s in wanted.items()
            if s.grove in known and key not in met
        ),
    )


def read(conn: sqlite3.Connection) -> tuple[Embedded | Gone, ...]:
    """What is shown here now, then what was chosen and is gone."""
    chosen = selections.listed(conn)
    found = resolve(snapshots.read(), chosen) if chosen else Resolved((), ())
    return (*found.shown, *found.gone)
