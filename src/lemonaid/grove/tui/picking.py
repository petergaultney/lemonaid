"""What an edit chosen in select mode acts on, and the prompt line while it asks what it needs."""

import dataclasses
from collections import abc

from ..layout.arrange import Arrangement
from ..model import Block, Lemon, Tree
from . import keys

_VERBS = {
    "rename": "renaming",
    "snooze": "snoozing",
    "archive": "archiving",
    "pin": "pinning or unpinning",
    "group": "moving to another group",
    "graft": "grafting",
    "color": "recoloring",
    "remove": "removing",
    "look": "looking around",
    "earlier": "moving to an earlier number:",
    "later": "moving to a later number:",
}


@dataclasses.dataclass(frozen=True)
class Target:
    action: str  # one of `selecting.VERBS`' values
    block: str  # the group it's drawn in: block 0's home group, or "" for lemons in no group
    groups: tuple[str, ...]  # every group with a tree for the session
    tree: str  # the tree's key, which is its tmux session, or "" for a block's color
    channel: str  # the lemon, or "" for the whole tree (for a rename, its session)
    name: str  # the current name, which a rename starts from
    # (channel, window) of each lemon on the tree; for a rename, in its session in every group
    lemons: tuple[tuple[str, str], ...]
    tagged: str = ""  # the lemon whose given name the tree's tag shows, "" when it's the session's
    # For a graft, (channel, label) of the main lemon of each tree it can join; "" puts it back
    trees: tuple[tuple[str, str], ...] = ()
    shown_by: tuple[str, ...] = ()  # each choice that shows them here, for another grove's lemons


def _picked(where: keys.Where, blocks: abc.Sequence[Block]) -> tuple[Block, Tree] | None:
    block = next((b for b in blocks if b.digit == where.block), None)
    tree = next((t for t in block.trees if t.key == where.picked_tree), None) if block else None
    return (block, tree) if block and tree else None


def _lemon(tree: Tree, channel: str) -> Lemon | None:
    return next((lemon for lemon in tree.lemons if lemon.channel == channel), None)


def renames_session(tree: Tree) -> bool:
    return bool(tree.lemons) and tree.lemons[0].session == tree.key


FAR = ("remove", "look")  # what can be done here with another grove's lemon


def refusal(action: str, tree: Tree) -> str:
    """Why *action* can't be made on *tree*, or ""."""
    grove = tree.lemons[0].grove if tree.lemons else ""
    if grove and action not in FAR:
        return f"it runs on {grove}, so it is changed there"
    if not grove and action in FAR:
        return "it runs here: that is for lemons shown from other groves"
    return ""


def edit_choices(action: str, tree: Tree) -> list[str]:
    """What *action* can act on, in turn: the whole tree, "", where it can, then each lemon."""
    whole = renames_session(tree) if action == "rename" else len(tree.lemons) > 1
    return [*([""] if whole else []), *(lemon.channel for lemon in tree.lemons)]


def _graft_choices(
    blocks: abc.Sequence[Block],
    arrangement: Arrangement,
    home: Block,
    tree: Tree,
    moving: abc.Iterable[Lemon],
) -> tuple[tuple[str, str], ...]:
    back = (("", "back to its own tree"),) if any(m.grafted_onto for m in moving) else ()
    return (
        *back,
        *(
            (host.channel, f"{b.digit}{spot.letter} {spot.label}")
            for b in sorted(blocks, key=lambda b: b.name != home.name)
            for t in sorted(b.trees, key=lambda t: arrangement.trees[(b.name, t.key)].letter)
            if t.key != tree.key
            and not any(m.grove for m in t.lemons)
            and (host := next((m for m in t.lemons if not m.grafted_onto), None))
            for spot in (arrangement.trees[(b.name, t.key)],)
        ),
    )


def target(
    where: keys.Where,
    blocks: abc.Sequence[Block],
    arrangement: Arrangement,
    block: Block,
    tree: Tree | None,
) -> Target:
    if tree is None:
        return Target(where.editing, block.name, (block.name,), "", "", block.name, ())

    lemon = _lemon(tree, where.picked_lemon)
    same = [(b, t) for b in blocks for t in b.trees if t.key == tree.key]
    residents = [  # those running in the session, wherever a graft draws them
        m
        for b in blocks
        for t in b.trees
        for m in t.lemons
        if m.session == tree.key and (t.key == tree.key or m.grafted_onto)
    ]
    return Target(
        where.editing,
        block.name or block.home,
        tuple(b.name for b, _ in same),
        tree.key,
        where.picked_lemon,
        lemon.name if lemon else tree.key,
        tuple(
            (m.channel, m.window) for m in (residents if where.editing == "rename" else tree.lemons)
        ),
        tree.lemons[0].channel if tree.lemons and tree.lemons[0].named else "",
        _graft_choices(blocks, arrangement, block, tree, [lemon] if lemon else tree.lemons)
        if where.editing == "graft"
        else (),
        tuple({m.shown_by: None for m in ([lemon] if lemon else tree.lemons) if m.shown_by}),
    )


def prompt(where: keys.Where, blocks: abc.Sequence[Block]) -> str:
    """What an edit under way is changing, or "" when none is."""
    if not where.editing:
        return ""

    verb = _VERBS[where.editing]
    found = _picked(where, blocks)
    if found is None:
        block = next((b for b in blocks if b.digit == where.block), None)
        return f"{verb} block {block.name if block else where.block}"

    _, tree = found
    lemon = _lemon(tree, where.picked_lemon)
    if lemon:
        return f"{verb} lemon {lemon.brief_id or lemon.name}"
    if where.editing == "rename":
        return f"{verb} tmux session {tree.key}"
    return f"{verb} all {len(tree.lemons)} lemons on {tree.key}"
