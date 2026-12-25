"""A tree with no leaves, standing where a tree whose session ended stood."""

import functools
from collections import abc

from ..kinds.kind import Kind
from . import crown, outlines
from .canvas import BACKGROUND, QUADRANTS, Canvas, mix, put, text
from .ground import noise, word_hash

# What a round crown leaves: bare branches over the trunk a live tree has.
_FORKED = (
    "\u259d\u2599 \u2588 \u259f\u2598",
    "  \u259c\u2588\u259b  ",
    "   \u2588   ",
)  # "▝▙ █ ▟▘"
# A few dead leaves still on a tree whose session ended recently: (column, row, quadrant).
_FORKED_LEAVES = ((1, -1, "\u2597"), (2, -1, "\u2584"), (4, -1, "\u2596"), (2, 0, "\u2598"))
_DEAD_LEAF = "#b8925e"
_WIDTH = 7
_SNAG_ROWS = 5  # a row of cells for each pair of pixels down, the last one bare trunk


@functools.lru_cache(maxsize=256)
def _snag(outline: outlines.Outline, seed: int) -> tuple[str, ...]:
    """What a crown with an *outline* leaves: a straight trunk, snapped at the top, with broken
    boughs to either side as long as the outline was wide there. *seed* breaks each its own way.
    """
    middle, tall = _WIDTH, 2 * _SNAG_ROWS  # in pixels, two to a cell each way
    lit = {(middle - 1, y) for y in range(tall)} | {(middle, y) for y in range(1, tall)}
    for y in range(1, tall - 2):
        side = -1 if (y + seed) % 2 else 1
        whole = 1.3 * middle * outlines.reach_at(outline, y / (tall - 3))
        length = min(middle - 1, max(1, round(whole * (0.65 + 0.5 * noise(seed, y)))))
        start = middle - 1 if side < 0 else middle
        lit |= {(start + side * n, y) for n in range(1, length + 1)}
    return tuple(
        "".join(
            QUADRANTS[
                sum(
                    bit
                    for dx, dy, bit in ((0, 0, 1), (1, 0, 2), (0, 1, 4), (1, 1, 8))
                    if (2 * x + dx, 2 * y + dy) in lit
                )
            ]
            for x in range(_WIDTH)
        )
        for y in range(_SNAG_ROWS)
    )


def _needles(picture: abc.Sequence[str]) -> tuple[tuple[int, int, str], ...]:
    """The end of a bough on each side of a snag, still in its dead needles."""
    ends = (
        (min if row % 2 else max)(x for x, char in enumerate(picture[row]) if char != " ")
        for row in range(1, _SNAG_ROWS - 1)
    )
    return tuple((x, row, picture[row][x]) for row, x in enumerate(ends, 1))


def draw(canvas: Canvas, kind: Kind, key: str, x: float, y: float, label: str = "") -> None:
    """The bare tree at (*x*, *y*) of the *kind* of tree called *key*; with *label*, its tree's
    name, it went recently, and keeps a few dead leaves and its name below it.
    """
    snag = _snag(kind.outline, word_hash(key) % 9973) if kind.outline else ()
    picture = snag or _FORKED
    left, bottom = round(x) - 3, round(y) + 1  # on the ground a live tree's trunk meets
    top = bottom - len(picture) + 1
    # Bark a little faded, lit and shaded, by crown paint.
    bark = dict(
        zip(
            (crown.BARK, crown.BARK_SHADE),
            (mix(shade, BACKGROUND, 0.2) for shade in kind.bark),
            strict=True,
        )
    )
    for col, row, char, drawn, back in crown.bare(picture, _WIDTH / 2):
        put(canvas, left + col, top + row, char, bark[drawn], bark.get(back))
    if not label:
        return

    for col, row, char in _needles(snag) if snag else _FORKED_LEAVES:
        put(canvas, left + col, top + row, char, _DEAD_LEAF)
    name = label if len(label) <= 20 else label[:19] + "\u2026"
    text(canvas, round(x) - len(name) // 2, bottom + 1, name, mix(_DEAD_LEAF, BACKGROUND, 0.3))
