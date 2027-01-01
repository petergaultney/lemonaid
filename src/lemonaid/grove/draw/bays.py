"""Which of the packhouse's sessions are drawn, and at which bay, when room runs short."""

from ..layout.arrange import Arrangement
from ..model import Block, Tree

# Lemons a zoomed bay lists before saying how many more, so every row of bays is the same
# height and no bay moves as sessions come, go or grow; fewer when the screen can't fit them.
_LEMONS = 5


def _saved(block: Block, arrangement: Arrangement) -> list[tuple[Tree, int]]:
    found = [(t, arrangement.trees[(block.name, t.key)].bay) for t in block.trees]
    return sorted(found, key=lambda each: each[1])


def _first(trees: list[Tree], count: int, chosen: str) -> list[Tree]:
    """The first *count* of *trees*, the last giving way to the one whose key is *chosen* if that
    would be left out."""
    return (
        trees[:count]
        if count < 1
        else trees[: count - 1]
        + ([t for t in trees[count:] if t.key == chosen] or trees[count - 1 : count])
    )


def lines(
    block: Block, arrangement: Arrangement, room: int, chosen: str = ""
) -> list[tuple[Tree, int]]:
    """Each drawn session and its line within `room` lines, in bay order.

    Sessions sit at their saved bays, two lines apart, while all of them fit that way. Otherwise
    they pack onto the lines of the sessions that exist, a blank line apart if that fits and
    one per line if not; when even that is too many, the last line is left for a count of the rest.
    """
    saved = _saved(block, arrangement)
    if all(bay * 2 < room for _, bay in saved):
        return [(t, bay * 2) for t, bay in saved]

    trees = [t for t, _ in saved]
    if len(trees) * 2 - 1 <= room:
        return [(t, i * 2) for i, t in enumerate(trees)]

    if len(trees) <= room:
        return list(zip(trees, range(room), strict=False))

    return list(zip(_first(trees, room - 1, chosen), range(room - 1), strict=False))


def lists(
    block: Block, arrangement: Arrangement, columns: int, room: int, chosen: str
) -> tuple[list[tuple[Tree, int]], int]:
    """Each session whose lemons are listed and its bay, in rows of `columns` within `room` lines,
    and how many lemons a list shows. A list is two lines taller than that, with a blank line
    below it. No sessions when not even one row of lists fits.

    Sessions stand at their saved bays while all of them fit that way. Otherwise they pack into
    the first bays, and those that still don't fit are left out, but never the `chosen` one.
    """

    def most(rows: int, least: int) -> int:
        return max(least, min(_LEMONS, room // rows - 3))

    saved = _saved(block, arrangement)
    # Rows for every bay the layout has saved, gone ones included, so a session leaving moves
    # no other bay; the count rises only when the packhouse holds more sessions than ever before.
    lemons = most(arrangement.bays.get(block.name, 0) // columns + 1, 2)
    if all(
        bay // columns * (lemons + 3) + min(len(t.lemons), lemons) + 2 <= room for t, bay in saved
    ):
        return saved, lemons

    # A list of one line has no room to say how many more, so only when none has more.
    least = min(2, max(len(t.lemons) for t, _ in saved))
    lemons = most(-(-len(saved) // columns), least)
    spots = (room + 1) // (lemons + 3) * columns
    trees = _first([t for t, _ in saved], spots, chosen)
    return [(t, i) for i, t in enumerate(trees)], lemons
