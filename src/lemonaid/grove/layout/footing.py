"""Where a tree may stand in its block: its trunk and its crown's lowest row on the block's ground,
and its crown within the block's sides.

Judged at the tree's smallest, which the layout shrinks a tree to near an edge, and a row to a
grove unit. A tag isn't judged: it slides and shortens to stay within its block's sides, and may
hang a row or two past its bottom edge where a grove unit is no taller than a row. Zoomed in, units
are taller, so the tag stays on the ground, and room kept for it there would look empty.
"""

from ..draw import ground, trees
from ..model import Plot, Tree
from . import sizes


def _reach(tree: Tree) -> tuple[int, int, float]:
    """How far the crown reaches left and right of the trunk, as placement measures a footprint,
    and how far below its center.
    """
    shape = trees.shape(tree, "x", sizes.SMALLEST)
    width = round(2 * shape.rx) + 2
    return width // 2, width - width // 2, shape.ry


def spills(tree: Tree, plot: Plot, x: float, y: float) -> bool:
    """Whether *tree* standing at (*x*, *y*) in *plot* reaches past the plot's box, but for a crown
    rising above it: such a tree stands afresh on its plot.
    """
    left, right, below = _reach(tree)
    return y < 0 or x - left < 0 or x + right > plot.w or y + below > plot.h


def refusal(tree: Tree, plot: Plot, x: float, y: float) -> str:
    """Why *tree* can't stand at (*x*, *y*) in *plot*, or "" when it can. Stricter than `spills`:
    the trunk and the crown's lowest row must also be on the block's rounded ground.
    """
    left, right, below = _reach(tree)
    if not ground.inside(plot, plot.x + x, plot.y + y):
        return "its trunk would be off the block"
    if x - left < 0:
        return "its crown would reach past the block's left edge"
    if x + right > plot.w:
        return "its crown would reach past the block's right edge"
    if y + below > plot.h or not ground.inside(plot, plot.x + x, plot.y + y + below):
        return "its crown would reach past the block's bottom edge"
    return ""
