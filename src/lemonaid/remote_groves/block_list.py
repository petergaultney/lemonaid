"""A block of another grove as a list of its lemons, one of them marked."""

import dataclasses

from rich.table import Column, Table
from rich.text import Text

from ..grove.draw import colors
from . import find

_COLUMNS = 8  # what `_row` gives


def lemons(found: find.Found) -> list[find.Found]:
    """Every lemon of its block, a tree at a time."""
    return [
        dataclasses.replace(found, tree=tree, lemon=lemon)
        for tree in found.block.trees
        for lemon in tree.lemons
    ]


def _row(found: find.Found, chosen: bool) -> list[Text]:
    lemon = found.lemon
    color = colors.fill(lemon.status) or colors.IDLE
    return [
        Text("▸" if chosen else " ", style="bold #f2d94e"),
        Text(found.key, style=colors.MUTED),
        Text.assemble(
            "" if lemon is found.tree.lemons[0] else "  ",  # under its tree's first
            ("● ", color),
            f"{lemon.emoji} " if lemon.emoji else "",
            (found.name, "bold"),
        ),
        Text(lemon.name if lemon.name != found.name else ""),
        Text(lemon.status or ("working" if lemon.working else ""), style=color),
        Text(" ".join(number for number, _ in lemon.prs)),
        Text(" ".join(filter(None, (lemon.model, lemon.context))), style=colors.MUTED),
        Text(lemon.age, style=colors.MUTED),
    ]


def drawn(marked: find.Found) -> Table:
    """The marked lemon's block."""
    table = Table.grid(*(Column(no_wrap=True) for _ in range(_COLUMNS)), padding=(0, 1))
    for each in lemons(marked):
        chosen = each.id == marked.id
        table.add_row(*_row(each, chosen), style="on #2d3442" if chosen else "")
    return table
