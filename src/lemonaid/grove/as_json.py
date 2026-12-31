"""The grove as plain data: what `grove show --json` prints and the grove window draws."""

import dataclasses
from collections import abc
from typing import Any

from .. import freshness
from .draw import colors
from .kinds import choosing
from .layout import arrange
from .model import Block, Lemon, Tree


def lemon(shown: Lemon, tree: Tree) -> dict[str, Any]:
    return {
        **dataclasses.asdict(shown),
        "far": shown.far,
        "fresh_ink": shown.fresh and freshness.ink(shown.fresh),
        "fresh_text": shown.fresh and freshness.legible(shown.fresh),
        "grove_color": tree.grove_color,
        "grove_at": list(tree.grove_at),
        "grove_ink": tree.grove_color and colors.ink_on(tree.grove_color),
    }


def grove(found: abc.Collection[Block], arrangement: arrange.Arrangement) -> dict[str, Any]:
    return {
        "blocks": [
            {
                "digit": block.digit,
                "group": block.name,
                "uid": block.uid,
                "home": block.home,
                "color": block.color,
                "ink": colors.ink_on(block.color),
                "plot": dataclasses.asdict(arrangement.plots[block.name]),
                "trees": [
                    {
                        "key": tree.key,
                        "uid": tree.uid,
                        "letter": standing.letter,
                        "label": standing.label,
                        "lead": tree.lead,
                        "far": tree.far,
                        "grove": tree.grove,
                        "grove_color": tree.grove_color,
                        "grove_at": list(tree.grove_at),
                        "grove_ink": tree.grove_color and colors.ink_on(tree.grove_color),
                        "kind": tree.kind.name,
                        "spot": [standing.cx, standing.cy],
                        "size": standing.size,
                        "bay": standing.bay,
                        "lemons": [lemon(each, tree) for each in tree.lemons],
                    }
                    for tree in block.trees
                    for standing in (arrangement.trees[(block.name, tree.key)],)
                ],
                "stumps": [
                    {
                        "key": stump.key,
                        "label": stump.label,
                        "kind": choosing.pick(stump.key, block.kinds).name,
                        "spot": [stump.cx, stump.cy],
                    }
                    for stump in arrangement.stumps.get(block.name, ())
                ],
            }
            for block in found
        ],
        "kinds": {
            kind.name: dataclasses.asdict(kind)
            for block in found
            for kind in (*block.kinds, *(tree.kind for tree in block.trees))
        },
        "open": [dataclasses.asdict(plot) for plot in arrangement.open],
        "roads": [list(map(list, road)) for road in arrangement.roads],
        "stream": list(map(list, arrangement.stream)),
        "error": None,
    }
