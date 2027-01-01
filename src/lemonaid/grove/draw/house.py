"""The packhouse: the lemons in no group, drawn as bays in a building at the grove's middle."""

import dataclasses
from collections import abc

from ..layout.arrange import Arrangement
from ..model import Block, Tree
from . import bays, colors, grove_chip, lemon_list
from .canvas import BACKGROUND, DOUBLE, Canvas, box, fill, mix, put, text, wide
from .plots import View

_FLOOR = "#1d1f24"
_ROOF = "#7a3b2e"


def _bay(
    canvas: Canvas,
    block: Block,
    tree: Tree,
    letter: str,
    label: str,
    x: int,
    y: int,
    width: int,
    phase: float,
) -> None:
    canvas.target = (block.digit, letter)
    status = colors.tree_status(tree.lemons)
    key = f" {block.digit}{letter} "
    if background := colors.fill(status):
        text(canvas, x, y, key, colors.on_status(status), background, bold=True)
    else:  # as a tree's tag draws its key cap without a status
        text(canvas, x, y, key, colors.TAG, colors.TEXT, bold=True)
    dots = len(tree.lemons) * 2
    main = tree.lemons[0]
    if main.pinned:
        put(canvas, x - 1, y, "▐", colors.TEXT, _FLOOR)
    shift = 3 if main.emoji else 0
    if main.emoji:
        wide(canvas, x + len(key) + 1, y, main.emoji, colors.TEXT, _FLOOR)
    at, room = x + len(key) + 1 + shift, width - 7 - dots - shift
    labeled = dataclasses.replace(tree, label=label)
    name = grove_chip.cut(labeled, room) if tree.grove else label
    text(canvas, at, y, name, colors.TEXT, _FLOOR, bold=True, limit=room)
    grove_chip.draw(canvas, labeled, name, at, y, _FLOOR)
    for i, lemon in enumerate(tree.lemons):
        put(
            canvas,
            x + width - dots + 2 * i,
            y,
            colors.lemon_glyph(lemon),
            colors.lemon_color(lemon, phase),
            _FLOOR,
            bold=True,
        )
    canvas.target = ()


def _lines(
    canvas: Canvas,
    block: Block,
    arrangement: Arrangement,
    building: tuple[int, int, int, int],
    phase: float,
    fade: abc.Callable[[Tree], float],
    chosen: str = "",
) -> dict[str, tuple[int, int, int, int]]:
    """The sessions on a line each inside *building*, and how many are left out; returns where
    each one drawn is."""
    x0, y0, w, h = building
    drawn = {}
    for tree, row in bays.lines(block, arrangement, h - 3, chosen):
        canvas.dim = fade(tree)
        standing = arrangement.trees[(block.name, tree.key)]
        drawn[tree.key] = (x0 + 2, y0 + 2 + row, w - 4, 1)
        _bay(
            canvas, block, tree, standing.letter, standing.label, x0 + 2, y0 + 2 + row, w - 4, phase
        )
        canvas.dim = 0.0
    if len(drawn) < len(block.trees):
        more = f"+{len(block.trees) - len(drawn)} more"
        text(canvas, x0 + 2, y0 + h - 2, more, colors.TEXT, _FLOOR)
    return drawn


def draw(
    canvas: Canvas,
    block: Block,
    arrangement: Arrangement,
    view: View,
    phase: float,
    fade: abc.Callable[[Tree], float],
) -> tuple[int, int, int, int]:
    """Draw the packhouse; return where it is, roof included, (x, y, w, h)."""
    plot = arrangement.plots[block.name]
    x0, y0 = (round(v) for v in view.screen(plot.x, plot.y))
    x1, y1 = (round(v) for v in view.screen(plot.x + plot.w, plot.y + plot.h))
    w, h = max(12, x1 - x0), max(5, y1 - y0)
    canvas.target = (block.digit,)
    fill(canvas, x0, y0 + 1, w, h - 1, _FLOOR)
    box(canvas, x0, y0 + 1, w, h - 1, mix(block.color, BACKGROUND, 0.3), DOUBLE)
    for col in range(x0 - 1, x0 + w + 1):
        put(canvas, col, y0, "▄", _ROOF)
    sign = f" {block.digit} PACKHOUSE "
    text(canvas, x0 + (w - len(sign)) // 2, y0, sign, "#0b0e13", block.color, bold=True)
    canvas.target = ()
    _lines(canvas, block, arrangement, (x0, y0, w, h), phase, fade)
    return x0 - 1, y0, w + 2, h


def _chosen(block: Block, arrangement: Arrangement, opened: str, selected: str) -> str:
    """The key of the session whose letter is *opened*, else of the one with lemon *selected*."""
    for tree in block.trees:
        letter = arrangement.trees[(block.name, tree.key)].letter
        if letter == opened if opened else selected in {n.channel for n in tree.lemons}:
            return tree.key

    return ""


def zoomed(
    canvas: Canvas,
    block: Block,
    arrangement: Arrangement,
    phase: float,
    hits: abc.Container[str] | None,
    opened: str,
    edited: str = "",
    flipped: bool = False,
    key_prefix: str = "",
    selected: str = "",
) -> dict[str, tuple[int, int, int, int]]:
    """The packhouse filling the screen, each session's lemons listed in its own bay, or the
    sessions on a line each when there is no room for a list; returns where each one shown went.
    The *opened* session, else the one with the *selected* lemon, is always shown.
    """
    x0, y0, w, h = 3, 2, canvas.width - 6, canvas.height - 4
    canvas.target = (block.digit,)
    fill(canvas, x0, y0 + 1, w, h - 1, _FLOOR)
    box(canvas, x0, y0 + 1, w, h - 1, mix(block.color, BACKGROUND, 0.3), DOUBLE)
    for col in range(x0 - 1, x0 + w + 1):
        put(canvas, col, y0, "▄", _ROOF)
    sign = f" {block.digit} PACKHOUSE "
    text(canvas, x0 + (w - len(sign)) // 2, y0, sign, "#0b0e13", block.color, bold=True)
    canvas.target = ()
    across = lemon_list.width(canvas.width)
    columns = max(1, (w - 2) // (across + 2))  # two cells between lists, none after the last
    chosen = _chosen(block, arrangement, opened, selected)
    shown, lemons = bays.lists(block, arrangement, columns, h - 4, chosen)
    if not shown:

        def fade(tree: Tree) -> float:
            return 0.0 if hits is None or any(n.channel in hits for n in tree.lemons) else 0.6

        return _lines(canvas, block, arrangement, (x0, y0, w, h), phase, fade, chosen)

    if len(shown) < len(block.trees):
        more = f" +{len(block.trees) - len(shown)} more "
        text(canvas, x0 + 2, y0 + h - 1, more, colors.TEXT, _FLOOR)
    drawn = {}
    for tree, bay in shown:
        row, column = divmod(bay, columns)
        letter = arrangement.trees[(block.name, tree.key)].letter
        x, y = x0 + 2 + column * (across + 2), y0 + 3 + row * (lemons + 3)
        drawn[tree.key] = (x, y, across, min(len(tree.lemons), lemons) + 2)
        canvas.target = (block.digit, letter)
        lemon_list.draw(
            canvas,
            x,
            y,
            tree,
            letter,
            block.color,
            phase,
            hits,
            letter == opened,
            lemons,
            edited,
            flipped,
            key_prefix + letter if key_prefix else "",
            across,
        )
        canvas.target = ()
    return drawn
