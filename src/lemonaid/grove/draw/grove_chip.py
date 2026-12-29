"""The name of the grove a tree's lemons run on, at the end of its label and in that grove's color."""

from ..model import Tree
from . import colors
from .canvas import Canvas, text

_LEAST = 3  # letters of a tree's own name worth keeping beside its grove's


def cut(tree: Tree, room: int) -> str:
    """The tree's label in *room* cells, its own name shortened before its grove's."""
    if len(tree.label) <= room:
        return tree.label

    own = room - 1 - len(tree.grove_end)
    if tree.grove_end and tree.label.endswith(tree.grove_end) and own >= _LEAST:
        return f"{tree.label[:own]}…{tree.grove_end}"

    return tree.label[: max(0, room - 1)] + "…"


def draw(canvas: Canvas, tree: Tree, line: str, x: int, y: int, behind: str) -> None:
    """Over *line*, drawn at (*x*, *y*) on *behind* with a cell to spare after it."""
    at = line.rfind(tree.grove_end) if tree.grove and tree.grove_color else -1
    if at < 0 or line[at + len(tree.grove_end) :].strip():
        return

    text(canvas, x + at, y, "  ", behind, behind)
    ink = colors.ink_on(tree.grove_color)
    text(canvas, x + at + 2, y, f" {tree.grove} ", ink, tree.grove_color, bold=True)
