"""The terminal grove's side of key_cases.json: what typed keys jump to and select. The grove
window's side is window/key_cases.test.js; a new kind of key gets a row there, which holds both.
"""

import dataclasses
import json
from pathlib import Path

import pytest

from lemonaid.grove.layout import arrange
from lemonaid.grove.layout.arrange import Arrangement
from lemonaid.grove.tui import keys, selecting

from .shared import NOW, block, lemon, tree

_TABLE = json.loads((Path(__file__).parent / "key_cases.json").read_text())


def _grove():
    blocks = tuple(
        block(
            b["group"],
            b["digit"],
            *(
                tree(
                    f"/{b['group']}/{t['letter']}",
                    *(lemon(f"claude:{name}") for name in t["lemons"]),
                )
                for t in b["trees"]
            ),
        )
        for b in _TABLE["blocks"]
    )
    arranged, _ = arrange.arrange(blocks, {"plots": {}, "trees": {}}, NOW)
    letters = {
        (b["group"], f"/{b['group']}/{t['letter']}"): t["letter"]
        for b in _TABLE["blocks"]
        for t in b["trees"]
    }
    lettered = {
        at: dataclasses.replace(spot, letter=letters[at]) for at, spot in arranged.trees.items()
    }
    return blocks, dataclasses.replace(arranged, trees=lettered)


_BLOCKS, _ARRANGEMENT = _grove()


def _selected(where: keys.Where, arrangement: Arrangement) -> str | None:
    if not where.selecting:
        return None
    if not where.selected_tree:
        return "nothing yet"
    if not where.selected_lemon:
        return f"${where.selected_tree}"
    return where.selected_lemon.removeprefix("claude:")


def _id(case: dict) -> str:
    return " ".join(case["keys"])


@pytest.mark.parametrize("case", [c for c in _TABLE["cases"] if "jumps" in c], ids=_id)
def test_typed_keys_jump(case):
    where, jumped = keys.Where(), ""
    for key in case["keys"]:
        where, channel = keys.step(where, key, _BLOCKS, _ARRANGEMENT)
        jumped = jumped or channel
    assert (jumped.removeprefix("claude:") or None) == case["jumps"]


@pytest.mark.parametrize("case", _TABLE["cases"], ids=_id)
def test_typed_keys_select(case):
    where = keys.Where()
    for key in ("tab", *case["keys"]):
        where, _, _ = selecting.step(where, key, _BLOCKS, _ARRANGEMENT)
    assert _selected(where, _ARRANGEMENT) == case["selects"]
