"""Other groves' chosen lemons, standing in this grove's blocks on trees of their own.

Each goes by a channel no local lemon can have (`remote_groves.opening`), so whatever looks a
channel up here finds nothing to jump to, edit or end.
"""

import dataclasses
from collections import abc

from ...groups.store import Group
from ...remote_groves import opening
from ...remote_groves.embedded import Embedded, Gone
from ..model import LOOSE, Block, Lemon, Tree
from . import attention

Shown = Embedded | Gone


def _lemon(each: Shown) -> Lemon:
    if isinstance(each, Gone):
        return Lemon(
            channel=each.channel,
            notification_id=0,
            name=f"the {each.by.kind} {each.by.label} is gone",
            brief_id="",
            status="",
            working=False,
            quiet=True,
            model="",
            provider="",
            context="",
            emoji="",
            pinned=False,
            born=0.0,
            session="",
            window="",
            hidden=False,
            named=True,
            grove=each.remote.name,
            shown_by=each.by.id,
            offline=True,
        )

    lemon, remote = each.found.lemon, each.found.remote
    offline = not each.counts
    return dataclasses.replace(
        lemon,
        channel=each.channel,
        parent=lemon.parent and opening.channel(remote.connection.id, lemon.parent),
        notification_id=0,
        grove=remote.name,
        shown_by=each.by.id,
        offline=offline,
        status="" if offline else lemon.status,
        working=lemon.working and not offline,
        unread=lemon.unread and not offline,
        quiet=lemon.quiet or offline,
        lead=False,
        pinned=False,
        grafted_onto="",
        jump_problem="",
    )


def _tree(each: Shown) -> tuple[str, str]:
    """The key, and the label but for its grove, of the tree it stands on here: one for each tree followed, there or in a
    followed block, and one of its own for each lemon kept, whose key here then stays the same
    whatever tree it moves to there."""
    if isinstance(each, Gone):
        return (
            opening.channel(each.by.grove, f"{each.by.kind}:{each.by.target}"),
            each.by.label,
        )

    tree, remote = each.found.tree, each.found.remote
    if each.by.kind == "lemon":
        kept = opening.channel(remote.connection.id, f"lemon:{each.by.target}")
        return kept, each.found.lemon.name

    key = opening.channel(remote.connection.id, f"tree:{tree.uid or tree.key}")
    return key, tree.label


def _trees(chosen: abc.Iterable[Shown]) -> tuple[Tree, ...]:
    standing: dict[tuple[str, str, str, str, tuple[str, ...]], list[Lemon]] = {}
    for each in chosen:
        remote = each.remote if isinstance(each, Gone) else each.found.remote
        of = (remote.name, remote.color, remote.connection.addresses)
        standing.setdefault((*_tree(each), *of), []).append(_lemon(each))
    return tuple(
        Tree(
            key,
            f"{own} · {grove}",
            attention.of_tree(lemons),
            False,
            grove=grove,
            grove_color=color,
            grove_at=addresses,
        )
        for (key, own, grove, color, addresses), lemons in standing.items()
    )


def embedded(
    blocks: abc.Sequence[Block],
    chosen: abc.Iterable[Shown],
    groups: abc.Iterable[Group],
    home: str,
    first: int,
    color: str,
    digits: abc.Mapping[str, str],
) -> tuple[Block, ...]:
    """*blocks* with each of *chosen* on a tree in the block of its group, or in block *first* when
    its group is none, the *home* one, or gone. A group with no lemon of its own gets a block for
    them, numbered by *digits*."""
    by_uid = {group.uid: group for group in groups}
    at: dict[str, list[Shown]] = {}
    for each in chosen:
        group = by_uid.get(each.by.group_uid)
        at.setdefault(group.name if group and group.name != home else "", []).append(each)
    has = {block.name for block in blocks}
    grown = [
        dataclasses.replace(block, trees=(*block.trees, *_trees(at.get(block.name, ()))))
        for block in blocks
    ]
    colors = {group.name: (group.color, group.uid) for group in by_uid.values()}
    added = [
        Block(name, digits[name], colors[name][0], _trees(each), uid=colors[name][1])
        if name
        else Block("", str(first), color, _trees(each), home, uid=LOOSE)
        for name, each in at.items()
        if name not in has
    ]
    order = {group.name: n for n, group in enumerate(by_uid.values())}
    return tuple(sorted([*grown, *added], key=lambda b: order.get(b.name, len(order))))


def groups_holding(chosen: abc.Iterable[Shown], groups: abc.Iterable[Group]) -> frozenset[str]:
    uids = {each.by.group_uid for each in chosen}
    return frozenset(group.name for group in groups if group.uid in uids)
