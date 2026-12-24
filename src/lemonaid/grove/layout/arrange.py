"""Give every block a plot and every tree a spot and a letter, keeping what was given before.

A group with no live lemons leaves its plot as open ground, and the next new group takes the
open plot nearest the middle. A plot keeps its size and place, clear of the roads and the
stream, however many trees its block gains. Trees stand in their plots as `stand` places them.
"""

import copy
import dataclasses
import functools
import math
import time
from typing import Any, NamedTuple

from ..model import WORLD_HEIGHT, WORLD_WIDTH, Block, Plot, Tree
from . import footing, landmarks, lead_spot, new_spots, placement, regrow, sizes, stand, terrain

_STUMP_NAMED_FOR = 2 * 3600  # a stump shows its tree's name, and a few dead leaves, this long


class Stump(NamedTuple):
    """A free spot, where a tree whose session ended stood."""

    cx: float
    cy: float
    gone_since: float
    label: str  # the name of the tree that stood there while it's recent, else ""
    key: str  # that tree's key, which its saved spot is kept under


@dataclasses.dataclass(frozen=True)
class Arrangement:
    plots: dict[str, Plot]  # by group name, "" for lemons in no group
    open: tuple[Plot, ...]
    trees: dict[tuple[str, str], stand.Standing]  # by (group name, tree key)
    stumps: dict[str, tuple[Stump, ...]]
    roads: tuple[tuple[tuple[int, int], ...], ...] = ()
    stream: tuple[tuple[int, int], ...] = ()
    bays: dict[str, int] = dataclasses.field(default_factory=dict)  # highest saved bay, gone or not


def _plot(data: dict[str, Any]) -> Plot:
    return Plot(
        data["x"], data["y"], data["w"], data["h"], data["roundness"], data["seed"], data["texture"]
    )


def _plot_data(plot: Plot) -> dict[str, Any]:
    return {**dataclasses.asdict(plot), "open_since": None}


def _place_plots(
    blocks: tuple[Block, ...], saved: dict[str, Any], ground: terrain.Covered, now: float
) -> None:
    plots = saved["plots"]
    live = {block.name for block in blocks}
    for name, data in plots.items():
        if name in live:
            data["open_since"] = None
        elif data.get("open_since") is None:
            data["open_since"] = now
    house = plots.get(landmarks.PACKHOUSE)
    if house and house.get("texture") != "house" and landmarks.has_house(saved):
        del plots[landmarks.PACKHOUSE]  # from before there was a packhouse: rebuild it
    for block in sorted(blocks, key=lambda b: b.name != landmarks.PACKHOUSE):  # it takes the middle
        if block.name in plots:
            continue

        taken = [(d["x"], d["y"], d["w"], d["h"]) for d in plots.values()]
        if block.name == landmarks.PACKHOUSE and landmarks.has_house(saved):
            plots[block.name] = _plot_data(landmarks.packhouse(len(block.trees), taken))
            continue

        open_plots = sorted(
            (
                name
                for name, data in plots.items()
                if data.get("open_since") is not None and name != landmarks.PACKHOUSE
            ),
            key=lambda name: math.hypot(
                plots[name]["x"] + plots[name]["w"] / 2 - WORLD_WIDTH / 2,
                (plots[name]["y"] + plots[name]["h"] / 2 - WORLD_HEIGHT / 2) * 2,
            ),
        )
        if open_plots:
            plots[block.name] = {**plots.pop(open_plots[0]), "open_since": None}
            plots[block.name].pop("crowd", None)  # its trees were another block's
            saved["trees"].pop(open_plots[0], None)
            continue

        # Its trees' ground, tags and the gaps between them included, and as much again as an
        # average one of them for a tree to come: the plot never grows to make room.
        grown = [new_spots.footprint(t, t.label, "x", 1.0) for t in block.trees]
        need = round(sum((w + 2) * (h + 2) for w, h, _ in grown) * (len(grown) + 1) / len(grown))
        smallest = [new_spots.footprint(t, t.label, "x", sizes.SMALLEST) for t in block.trees]
        largest = (max(f[0] for f in smallest), max(f[1] for f in smallest))
        plots[block.name] = _plot_data(
            placement.new_plot(
                block.name,
                placement.plot_size(need, largest),
                taken,
                # the roads meet at the middle, under block 0 as under the packhouse
                (lambda _: False)
                if block.name == landmarks.PACKHOUSE
                else functools.partial(terrain.crosses_box, ground, gap=terrain.GAP),
            )
        )


def _toward_middle(plot: Plot, saved: dict[str, Any]) -> tuple[float, float] | None:
    """The grove's middle (`landmarks.middle`) relative to *plot*'s corner, or None for the
    packhouse.
    """
    found = None if plot.texture == "house" else landmarks.gathering(saved)
    return found and (found[0] - plot.x, found[1] - plot.y)


def _off(w: int, h: int, spot: dict[str, Any]) -> bool:
    """Whether a tree's spot reaches past a *w* by *h* plot, but for a crown rising above it: the
    ground placement gave it, or, for a spot saved without one or chosen in the window, its middle.
    """
    if "x" not in spot:
        return True  # waiting to stand afresh
    if "w" not in spot or spot.get("window"):
        return not (-0.5 <= spot["x"] <= w and -0.5 <= spot["y"] <= h)  # as `ground.inside` starts

    x, y = spot["x"] - spot["w"] // 2, spot["y"] - spot["top"]
    return x < 0 or spot["y"] < 0 or x + spot["w"] > w or y + spot["h"] > h


def _spills(tree: Tree, plot: Plot, spot: dict[str, Any]) -> bool:
    """Whether a tree's spot is off its plot, both as it was placed and as `footing` judges where
    a gardener may stand it: a tree grown wider by its plot's edge stays, and so does one stood
    where a gardener may.
    """
    if "x" not in spot:
        return True  # waiting to stand afresh

    return _off(plot.w, plot.h, spot) and footing.spills(tree, plot, spot["x"], spot["y"])


def _spilled(block: Block, plot: Plot, spots: dict[str, Any]) -> list[Tree]:
    return [tree for tree in block.trees if not tree.lead and _spills(tree, plot, spots[tree.key])]


def cut_off(plot: dict[str, Any], spots: dict[str, Any]) -> list[str]:
    """The keys of saved tree *spots* that reach past saved *plot*, for all but a crown."""
    return [key for key, spot in spots.items() if "x" in spot and _off(plot["w"], plot["h"], spot)]


def _free_lead(block: Block, plot: Plot, spots: dict[str, Any]) -> None:
    """Forget a lead spot off its plot, for the lead to be given a spot on it again."""
    lead = next((t for t in block.trees if t.lead), None)
    if lead and lead_spot.KEY in spots and _spills(lead, plot, spots[lead_spot.KEY]):
        del spots[lead_spot.KEY]


def _stand(block: Block, kept: dict[str, Any], now: float) -> dict[str, stand.Standing]:
    """Where *block*'s trees stand. A tree saved off its plot stands afresh on it, squeezed in
    among the others if it must be: a block keeps its size whatever its trees.
    """
    plot = _plot(kept["plots"][block.name])
    house = plot.texture == "house"
    toward = _toward_middle(plot, kept)
    if block.name in kept["trees"] and not house:
        _free_lead(block, plot, kept["trees"][block.name])
    standing = stand.stand_trees(block, plot, kept, now, toward, bays=house)
    spots = kept["trees"][block.name]
    spilled = [] if house else _spilled(block, plot, spots)
    if not spilled:
        return standing

    for tree in spilled:
        spots[tree.key] = {"letter": spots[tree.key]["letter"]}
    return stand.stand_trees(block, plot, kept, now, toward, bays=False)


def arrange(
    blocks: tuple[Block, ...], saved: dict[str, Any], now: float | None = None
) -> tuple[Arrangement, dict[str, Any]]:
    """The layout for *blocks*, and the saved layout to keep for next time."""
    now = time.time() if now is None else now
    kept = copy.deepcopy(saved)
    kept.setdefault("roads", landmarks.default_roads())
    kept.setdefault("stream", landmarks.default_stream())
    ground = terrain.of_saved(kept)
    regrow.regrow(kept, ground)
    _place_plots(blocks, kept, ground, now)
    terrain.move_off(kept, ground)
    standing = {
        (block.name, key): spot
        for block in blocks
        for key, spot in _stand(block, kept, now).items()
    }
    plots = {block.name: _plot(kept["plots"][block.name]) for block in blocks}
    stumps = {
        block.name: tuple(
            Stump(
                s["x"],
                s["y"],
                s["gone_since"],
                s.get("label", key) if now - s["gone_since"] < _STUMP_NAMED_FOR else "",
                key,
            )
            for key, s in kept["trees"].get(block.name, {}).items()
            if s.get("gone_since")
        )
        for block in blocks
    }
    open_plots = tuple(_plot(d) for d in kept["plots"].values() if d.get("open_since") is not None)
    roads = tuple(tuple((x, y) for x, y in road) for road in kept["roads"])
    stream = tuple((x, y) for x, y in kept["stream"])
    bays = {
        block.name: max(
            (s["bay"] for s in kept["trees"].get(block.name, {}).values() if "bay" in s), default=0
        )
        for block in blocks
    }
    return Arrangement(plots, open_plots, standing, stumps, roads, stream, bays), kept
