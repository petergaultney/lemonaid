"""What a kind of tree is: its shape, its colors, and how a lemon looks hanging on it.

A kind is plain data because two programs draw it: the terminal grove (`grove/draw/`) and the
window's page, which gets it as JSON (`as_json.py`).
"""

import dataclasses


@dataclasses.dataclass(frozen=True)
class Fruit:
    """How a lemon looks. What it says is the grove's on every kind: its status's color, its
    pulse, and the marks for a search match and for a lemon there is no jumping to.
    """

    # In the terminal: (a lemon, a `done` lemon), a cell each. A lemon keeps the pair it gets.
    glyphs: tuple[tuple[str, str], ...]
    # In the window, smallest first: rows of cells that are lit (h), plain (f), shaded (s), gold
    # (g) or bare (.). Only a lemon near the top of its tree gets the smallest.
    sprites: tuple[tuple[str, ...], ...]
    cap: str = ""  # in the terminal, drawn in gold in the cell above a lemon


@dataclasses.dataclass(frozen=True)
class Kind:
    """A kind draws inside the room the layout gives any tree, so changing kinds moves none."""

    name: str  # what config calls it
    leaf: tuple[str, str, str, str]  # the crown's shades, darkest first
    lead_leaf: tuple[str, str, str, str]  # the same for a group's lead tree
    bark: tuple[str, str]  # lit, shaded
    fruit: Fruit
    # The crown's silhouette, top to foot: (how far down, 0 to 1; how far it reaches to either
    # side, as a fraction of its room's half width). Two points equally far down make a step.
    # Empty for the round crown of leaf clumps that each drawing grows itself.
    outline: tuple[tuple[float, float], ...] = ()
    # Whether each tier of an outline hangs in uneven boughs and shades what is under it. Without
    # them the outline is drawn as it is, and its steps only notch the edge.
    boughs: bool = True
