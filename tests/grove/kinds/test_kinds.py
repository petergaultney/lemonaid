"""Every kind of tree draws, holds its lemons and keeps to its room, as a kind anyone adds must."""

import dataclasses
import itertools

import pytest

from lemonaid.grove.draw import canvas, hanging, outlines, trees
from lemonaid.grove.kinds import citrus, conifers
from lemonaid.grove.kinds.kind import Fruit, Kind
from lemonaid.grove.layout import arrange

from ..shared import NOW, block, lemon, tree

# As someone might bring their own: a flat-topped thing with a waist.
_HOURGLASS = Kind(
    "hourglass",
    ("#101010", "#202020", "#303030", "#404040"),
    ("#111111", "#212121", "#313131", "#414141"),
    ("#505050", "#454545"),
    Fruit((("+", "-"),), (("hfs",),), "!"),
    ((0, 0.8), (0.5, 0.4), (1, 0.8)),
)
_KINDS = (citrus.CITRUS, *conifers.ALL, _HOURGLASS)
_each_kind = pytest.mark.parametrize("kind", _KINDS, ids=lambda kind: kind.name)


def _grown(kind: Kind, count: int = 1, **more: object):
    found = tree("t", *(lemon(f"claude:{i}") for i in range(count)))
    return dataclasses.replace(found, kind=kind, **more)


@_each_kind
def test_a_kinds_outline_runs_from_its_top_to_its_foot_within_its_room(kind):
    downs = [down for down, _ in kind.outline]
    assert downs == sorted(downs)
    assert not downs or (downs[0], downs[-1]) == (0, 1)
    assert all(0 <= wide <= 1 for _, wide in kind.outline)


@_each_kind
def test_a_kinds_sprites_are_whole_rectangles_of_known_cells(kind):
    for sprite in kind.fruit.sprites:
        assert len({len(row) for row in sprite}) == 1
        assert set("".join(sprite)) <= set("hfsg.")


@_each_kind
def test_every_lemon_hangs_on_a_tree_of_any_kind_and_size(kind):
    for count, size, offset in itertools.product((1, 2, 5, 8), (0.45, 1.0, 1.9), (0.0, 0.5)):
        s = trees.shape(_grown(kind, count), "t", size)
        center = (40.3, 20.0 + offset)
        solid, _ = trees._crown(canvas.blank(80, 40), s, *center, kind.leaf, kind.bark)
        spots = hanging.spots(solid, center, (s.rx, s.ry), count, seed=7)
        assert len(set(spots)) == count, (count, size, offset)


def test_a_new_kind_is_drawn_in_its_own_colors_and_characters():
    done = lemon("claude:done", status="done")
    grown = _grown(_HOURGLASS, lemons=(lemon("claude:a"), done))
    picture = canvas.blank(60, 30)
    trees.draw(picture, grown, trees.shape(grown, "t", 1.9), 30.0, 15.0, 0.0)
    cells = [cell for row in picture.rows for cell in row]
    assert {"+", "-", "!"} <= {cell.char for cell in cells}
    assert {cell.fg for cell in cells} & set(_HOURGLASS.leaf)
    assert not {cell.fg for cell in cells} & set(citrus.CITRUS.leaf)


def test_a_lemon_there_is_no_jumping_to_is_marked_on_every_kind():
    lost = dataclasses.replace(lemon("claude:a"), jump_problem="its pane is gone")
    grown = _grown(_HOURGLASS, lemons=(lost,))
    picture = canvas.blank(60, 30)
    trees.draw(picture, grown, trees.shape(grown, "t", 1.9), 30.0, 15.0, 0.0)
    assert "x" in {cell.char for row in picture.rows for cell in row}


def test_changing_kinds_moves_and_resizes_no_tree():
    def laid_out(kind: Kind) -> dict:
        grown = [dataclasses.replace(tree(name), kind=kind) for name in ("ada", "ben", "cy")]
        return arrange.arrange((block("g", "1", *grown),), {"plots": {}, "trees": {}}, NOW)[1]

    assert all(laid_out(kind) == laid_out(citrus.CITRUS) for kind in _KINDS)


def test_an_outline_steps_in_where_two_points_are_level():
    tiers = ((0, 0.0), (0.5, 0.6), (0.5, 0.2), (1, 1.0))
    assert outlines.reach_at(tiers, 0.25) == pytest.approx(0.3)
    assert outlines.reach_at(tiers, 0.5) == pytest.approx(0.2)
    assert outlines.reach_at(tiers, 1.0) == pytest.approx(1.0)


def test_the_very_tip_of_a_pointed_outline_is_bare():
    pointed = outlines.grow(((0, 0), (1, 1)), 4, 2, seed=7)
    assert pointed.shade(0, pointed.extent[1]) is None
    assert pointed.shade(0, pointed.extent[1] + 0.5) is not None


def test_without_boughs_the_edge_is_the_outline_itself():
    smooth = outlines.grow(((0, 0), (0.5, 1), (0.5, 0.2), (1, 1)), 10, 4, seed=7, boughs=False)
    step = (smooth.top + smooth.bottom) / 2
    assert smooth.shade(9.5, step - 0.05) is not None
    assert smooth.shade(2.5, step) is None
