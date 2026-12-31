"""Where each tree stands in its plot, with its letter and size, keeping what was given before.

A tree that goes leaves a free spot, and the next new tree in its block takes the oldest one.
A tree standing on an older one's ground moves to free ground, keeping its letter.
"""

import dataclasses
import itertools
from collections import abc
from typing import Any

from ..model import Block, Plot, Tree
from . import labels, lead_spot, letters, new_spots, room, sizes

_FORGET_SPOTS_AFTER = 30 * 86400


@dataclasses.dataclass(frozen=True)
class Standing:
    cx: float  # the crown's center, relative to the plot; whole units but where the window put it
    cy: float
    letter: str  # `l` while the tree holds the group's lead
    label: str
    size: float  # 1 for a grown tree in a roomy block
    bay: int = -1  # its bay in the packhouse, kept if still free when it returns; -1 elsewhere


def _spaced(
    block: Block,
    grown: dict[str, float],
    drawn: dict[str, float],
    spots: dict[str, Any],
    plot: Plot,
) -> dict[str, float]:
    """*drawn* shrunk where trees would grow into each other. Saved spots never move, and a tree
    keeps the size it was last drawn at unless that would crowd it, until it grows older: a
    neighbor losing lemons gives it room it doesn't take, so nothing moves for no benefit.
    """
    positions = {
        t.key: (lead_spot.standing_at(t, spots)["x"], lead_spot.standing_at(t, spots)["y"])
        for t in block.trees
    }
    fitted = sizes.spaced(block, drawn, positions, plot)[0]
    for tree in block.trees:
        spot = spots[tree.key]
        if spot.get("grown") == grown[tree.key] and "size" in spot:
            fitted[tree.key] = min(fitted[tree.key], spot["size"])
        spot["size"], spot["grown"] = fitted[tree.key], grown[tree.key]
    return fitted


def _parent(block: Block, tree: Tree, spots: dict[str, Any]) -> Tree | None:
    """The standing tree in *block* that holds the parent of *tree*'s main lemon."""
    parent = tree.lemons[0].parent
    if not parent:
        return None

    standing = (t for t in block.trees if t is not tree and "x" in spots.get(t.key, {}))
    return next((t for t in standing if any(m.channel == parent for m in t.lemons)), None)


def _anchor(
    block: Block, tree: Tree, spots: dict[str, Any], toward: tuple[float, float] | None
) -> tuple[float, float] | None:
    """Where *tree*, new to *block*, stands nearest: its parent's tree, else the lead's, else the
    oldest tree standing, else the packhouse (*toward*), so a block's trees keep together.
    """
    standing = [t for t in block.trees if "x" in spots.get(t.key, {})]
    first = (
        _parent(block, tree, spots)
        or next((t for t in standing if t.lead), None)
        or min(standing, key=lambda t: (t.born, t.key), default=None)
    )
    if first is None:
        return toward

    at = lead_spot.standing_at(first, spots)
    return at["x"], at["y"]


def _untangle(
    block: Block,
    short: dict[str, str],
    drawn: dict[str, float],
    plot: Plot,
    spots: dict[str, Any],
    now: float,
) -> None:
    oldest_first = sorted(block.trees, key=lambda t: (not t.lead, t.born, t.key))
    # At their smallest: trees that only grow into each other are shrunk apart, not moved.
    for tree, _ in room.tangled(
        (t, room.footprint(t, short[t.key], "x", sizes.SMALLEST, at["x"], at["y"]))
        for t in oldest_first
        for at in [lead_spot.standing_at(t, spots)]
        if not at.get("window")  # chosen by the trees the window draws, not by these footprints
    ):
        letter = spots[tree.key]["letter"]
        others = {k: v for k, v in spots.items() if k != tree.key}
        moved = new_spots.clear_spot(tree, short[tree.key], letter, drawn[tree.key], plot, others)
        if moved is None and not spots[tree.key].get("squeezed"):
            # In over the others where it covers the least; one already squeezed in stays put.
            moved = new_spots.new_spot(
                tree, short[tree.key], drawn[tree.key], plot, others, now, False
            )
        if moved:
            spots[tree.key] = {**moved, "letter": letter}


def _lowest(taken: abc.Container[int]) -> int:
    return next(bay for bay in itertools.count() if bay not in taken)


def _give_bays(
    trees: abc.Iterable[Tree], spots: dict[str, Any], back: abc.Container[str], now: float
) -> None:
    """Give each of *trees* a bay of its own: the one it has, unless another holds it, else a free
    one. One that came *back* gives way to the tree that took its bay while it was gone.

    Views that show different trees save one layout, so a tree gone from this one may stand in
    another. A tree moved off a shared bay keeps clear of those gone less than a day, or the views
    would pass the clash around for ever.
    """
    held: set[int] = set()
    new, moved = [], []
    for tree in sorted(trees, key=lambda t: t.key in back):
        bay = spots[tree.key].get("bay")
        if bay is None:
            new.append(tree)
        elif bay in held:
            moved.append(tree)
        else:
            held.add(bay)
    recent = {
        s["bay"]
        for s in spots.values()
        if "bay" in s and s.get("gone_since") and now - s["gone_since"] < new_spots.DAY
    }
    for tree in moved:
        spots[tree.key]["bay"] = _lowest(held | recent)
        held.add(spots[tree.key]["bay"])
    for tree in new:
        spots[tree.key]["bay"] = _lowest(held)
        held.add(spots[tree.key]["bay"])


def stand_trees(
    block: Block,
    plot: Plot,
    saved: dict[str, Any],
    now: float,
    toward: tuple[float, float] | None = None,
    bays: bool = False,
) -> dict[str, Standing]:
    """Where each of *block*'s trees stands. *toward*, the packhouse relative to the plot's
    corner, is where the block's lead stands nearest; without it the lead keeps its own spot.
    With *bays*, for the packhouse, each tree also gets a bay.
    """
    spots: dict[str, Any] = saved["trees"].setdefault(block.name, {})
    live = {tree.key for tree in block.trees} | {lead_spot.KEY}
    back = {key for key, spot in spots.items() if key in live and spot.get("gone_since")}
    for key, spot in spots.items():
        if key in live:
            spot["gone_since"] = None
        elif spot.get("gone_since") is None:
            spot["gone_since"] = now
    for key in [
        k
        for k, s in spots.items()
        if s.get("gone_since") and now - s["gone_since"] > _FORGET_SPOTS_AFTER
    ]:
        del spots[key]

    derived = labels.labels(block.name, [tree.key for tree in block.trees])
    # A tree takes the name given to its main lemon, as the inbox shows it; else its session's.
    # A packhouse bay holding one lemon takes that lemon's name either way: tmux's own `22` says
    # nothing, and the session only groups lemons when there are several. So does a chat lemon's
    # tree, keyed by its channel: the words of a session id say nothing either. A tree of another
    # grove's lemons is labelled with that grove already.
    short = {
        t.key: t.label
        if t.lemons[0].grove
        else labels.without_group(block.name, t.lemons[0].name)
        if t.lemons[0].named or (bays and len(t.lemons) == 1) or t.key == t.lemons[0].channel
        else derived[t.key]
        for t in block.trees
    }
    grown = {tree.key: sizes.growth(tree.born, now) for tree in block.trees}
    # Kept from the block's first layout, so lemons coming and going never resize its trees.
    crowd = saved["plots"][block.name].setdefault("crowd", sizes.crowding(plot, block, grown))
    drawn = {key: size * crowd for key, size in grown.items()}

    for tree in block.trees:
        if tree.key not in spots:
            spots[tree.key] = new_spots.new_spot(
                tree,
                short[tree.key],
                drawn[tree.key],
                plot,
                spots,
                now,
                # A bay is drawn wherever its spot is, and the spot may be another view's tree's.
                reuse=not bays,
                toward=_anchor(block, tree, spots, toward),
                near=_parent(block, tree, spots) is not None,
            )
        elif "x" not in spots[tree.key]:  # given up, to stand afresh on its plot
            others = {k: v for k, v in spots.items() if k != tree.key}
            spots[tree.key] = {
                **new_spots.new_spot(
                    tree,
                    short[tree.key],
                    drawn[tree.key],
                    plot,
                    others,
                    now,
                    False,
                    _anchor(block, tree, others, toward),
                ),
                "letter": spots[tree.key]["letter"],
            }
    if bays:
        _give_bays(block.trees, spots, back, now)
    lead = next((tree for tree in block.trees if tree.lead), None)
    if lead and toward and lead_spot.KEY not in spots:
        lead_spot.reserve(block, lead, short, drawn, plot, spots, now, toward)
    if not bays:
        _untangle(block, short, drawn, plot, spots, now)
    drawn = _spaced(block, grown, drawn, spots, plot)
    standing: dict[str, Standing] = {}
    letters.settle(block.trees, spots, short)
    for tree in block.trees:
        spot = spots[tree.key]
        spot["label"] = short[tree.key]  # for its stump to show for a while once it goes
        letter = labels.LEAD_LETTER if tree.lead else spot["letter"]
        stands = lead_spot.standing_at(tree, spots)
        standing[tree.key] = Standing(
            stands["x"], stands["y"], letter, short[tree.key], drawn[tree.key], spot.get("bay", -1)
        )
    return standing
