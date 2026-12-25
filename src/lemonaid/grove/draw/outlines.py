"""A crown drawn from its kind's outline: a silhouette, lit from the upper left, its tiers
hanging in ragged boughs that shade the one below.
"""

import dataclasses
import functools
import itertools
from collections import abc

from .ground import noise

Outline = tuple[tuple[float, float], ...]  # `Kind.outline`

# How far past the crown's room it reaches, in the room's half height: up to the space the layout
# keeps above any crown, and down to where a round crown ends.
_ABOVE, _BELOW = 1.45, 0.85


def reach_at(outline: Outline, down: float) -> float:
    """How far *outline* reaches to either side, *down* of the way from its top: below the step
    where it has one.
    """
    for (above, wide), (below, wider) in reversed(tuple(itertools.pairwise(outline))):
        if above <= down and above < below:
            return wide + (wider - wide) * min(1.0, (down - above) / (below - above))

    return outline[0][1]


@dataclasses.dataclass(frozen=True)
class Outlined:
    """A crown's leaves (`crown.Leaves`), *rx* across at an outline's full reach."""

    outline: Outline
    rx: float
    top: float  # rows from its center, negative
    bottom: float
    seed: int
    boughs: bool  # `Kind.boughs`
    forks: bool = False

    @functools.cached_property
    def extent(self) -> tuple[float, float, float, float]:
        widest = self.rx * max(wide for _, wide in self.outline)
        return -widest, self.top, widest, self.bottom

    def _half(self, dy: float) -> float:
        down = (dy - self.top) / (self.bottom - self.top)
        return self.rx * reach_at(self.outline, max(0.0, down))

    def _hung(self, dx: float, dy: float) -> float:
        """How far down the outline (*dx*, *dy*) falls: each tier's hem hangs in uneven boughs,
        lowest in the middle, more so further down.
        """
        if not self.boughs:
            return dy

        half = self._half(dy)
        bow = min(1.0, (dx / half) ** 2) if half else 0.0
        ragged = noise(self.seed + round(1.5 * dx), round(dy))
        return dy + (dy - self.top) * (0.03 * bow + 0.06 * ragged)

    def shade(self, dx: float, dy: float) -> int | None:
        at, tall = self._hung(dx, dy), self.bottom - self.top
        half = self._half(at)
        if not self.top <= dy <= self.bottom or abs(dx) >= half:
            return None

        speckle = noise(self.seed + round(2 * dx), round(2 * dy)) - 0.5
        lit = 0.7 - 0.4 * dx / half - 0.25 * (dy - self.top) / tall + 0.45 * speckle
        leaf = 3 if lit > 0.9 else 2 if lit > 0.55 else 1
        if not self.boughs:
            return leaf

        if self._half(at - 0.04 * tall) > half:
            return max(0, leaf - 2)

        return max(0, leaf - 1) if self._half(at - 0.08 * tall) > half else leaf


def grow(
    outline: abc.Sequence[tuple[float, float]], rx: float, ry: float, seed: int, boughs: bool = True
) -> Outlined:
    """The crown *outline* makes in the room of a round one *rx* across and *ry* down."""
    return Outlined(tuple(outline), rx, -_ABOVE * ry, _BELOW * ry, seed, boughs)
