"""A crown's leaves as pixels, four to a cell, each shaded as part of a clump lit from the upper
left, with its trunk showing between the clumps, then packed into quadrant characters of at
most two colors a cell.
"""

import functools
import typing as ty
from collections import abc

from .canvas import QUADRANTS

# A pixel's paint: a leaf shade, 0 darkest to 3 lightest; bark lit or shaded; or none.
BARK, BARK_SHADE, NONE = 4, 5, -1
_QUARTERS = ((0.25, 0.25, 1), (0.75, 0.25, 2), (0.25, 0.75, 4), (0.75, 0.75, 8))


class Leaves(ty.Protocol):
    """A crown's leaves, wherever its center is: what a kind of crown is to the drawing."""

    @property
    def forks(self) -> bool:
        """Whether the trunk shows between the leaves, forking upward."""
        ...

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """The box the leaves reach, from the center: (left, top, right, bottom)."""
        ...

    def shade(self, dx: float, dy: float) -> int | None:
        """The leaf shade at (*dx*, *dy*) from the center, 0 darkest to 3, or None where bare."""
        ...


def _paint(
    leaves: Leaves,
    dx: float,
    dy: float,
    trunk: float,
    bark: int,
) -> int:
    """A pixel's paint; *trunk* is the trunk's middle, relative to the crown's center, and *bark*
    its width in half cells.
    """
    shade = leaves.shade(dx, dy)
    if shade is not None:
        return shade

    bottom = leaves.extent[3]
    spread = bark / 4 + max(0.0, bottom - 0.8 - dy) * 0.9
    if not leaves.forks or not 0 <= dy <= bottom or abs(dx - trunk) > spread:
        return NONE

    return _bark(dx, trunk)


def _bark(dx: float, trunk: float) -> int:
    return BARK if dx < trunk else BARK_SHADE


def _apart(a: int, b: int) -> int:
    if a < BARK and b < BARK:
        return abs(a - b)

    return 0 if a == b else 1 if a >= BARK and b >= BARK else 4


def _pack(paints: abc.Sequence[int]) -> tuple[int, int, int]:
    """A cell's four pixel paints as (quadrant bits, paint drawn, paint behind or NONE)."""
    present = [paint for paint in paints if paint != NONE]
    if len(present) < 4:
        # At the crown's edge: one paint, the most common, the darker leaf on a tie.
        paint = max(sorted(set(present)), key=present.count)
        return (
            sum(bit for p, (_, _, bit) in zip(paints, _QUARTERS, strict=True) if p != NONE),
            paint,
            NONE,
        )

    distinct = sorted(set(present))
    back, drawn = min(
        ((a, b) for a in distinct for b in distinct if a <= b),
        key=lambda pair: (sum(min(_apart(p, pair[0]), _apart(p, pair[1])) for p in present), pair),
    )
    if back == drawn:
        return 15, drawn, back

    bits = sum(
        bit
        for p, (_, _, bit) in zip(paints, _QUARTERS, strict=True)
        if _apart(p, drawn) < _apart(p, back) or p == drawn
    )
    return bits, drawn, back


def _shaded(
    leaves: Leaves,
    center: tuple[float, float],
    trunk: int,
    bark: int,
    left: int,
    top: int,
    right: int,
    bottom: int,
) -> abc.Iterator[tuple[int, int, str, int, int]]:
    ax, ay = center
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            paints = [
                _paint(leaves, x + qx - ax, y + qy - ay, trunk + 0.5 - ax, bark)
                for qx, qy, _ in _QUARTERS
            ]
            if max(paints) == NONE:
                continue

            bits, drawn, back = _pack(paints)
            yield x, y, QUADRANTS[bits], drawn, back


@functools.lru_cache(maxsize=1024)
def cells(
    leaves: Leaves,
    center: tuple[float, float],
    reach: tuple[int, int, int, int],
    trunk: int,
    bark: int = 2,
) -> tuple[tuple[int, int, str, int, int], ...]:
    """Each crown cell as (x, y, char, paint drawn, paint behind or NONE), with *leaves* around
    *center*, and the trunk in column *trunk*, *bark* half cells wide. *reach* bounds the cells to
    look at, (left, top, right, bottom).
    """
    left, top, right, bottom = reach
    return tuple(_shaded(leaves, center, trunk, bark, left, top, right, bottom))


def bare(picture: abc.Sequence[str], trunk: float) -> abc.Iterator[tuple[int, int, str, int, int]]:
    """A tree with no leaves, drawn in *picture*'s quadrant characters, its bark lit as a crown's
    trunk is around *trunk*, the trunk's middle in cells from the picture's left: each cell as
    (x, y, char, paint drawn, paint behind or NONE), from the picture's top left.
    """
    for y, line in enumerate(picture):
        for x, char in enumerate(line):
            bits = QUADRANTS.index(char)
            if bits:
                paints = [_bark(x + qx, trunk) if bits & bit else NONE for qx, _, bit in _QUARTERS]
                packed, drawn, back = _pack(paints)
                yield x, y, QUADRANTS[packed], drawn, back
