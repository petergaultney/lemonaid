"""The grove as plain data: what `grove show --json` prints and the grove window draws."""

import dataclasses
from collections import abc
from typing import Any

from .. import freshness
from .draw import colors
from .kinds import choosing
from .layout import arrange
from .model import Block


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
                        "lemons": [
                            {
                                **dataclasses.asdict(lemon),
                                "far": lemon.far,
                                "fresh_ink": lemon.fresh and freshness.ink(lemon.fresh),
                                "fresh_text": lemon.fresh and freshness.legible(lemon.fresh),
                                "grove_color": tree.grove_color,
                                "grove_at": list(tree.grove_at),
                                "grove_ink": tree.grove_color and colors.ink_on(tree.grove_color),
                            }
                            for lemon in tree.lemons
                        ],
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
