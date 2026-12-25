import pytest

from lemonaid.grove.draw import bare_trees, canvas
from lemonaid.grove.kinds import citrus, conifers


def _drawn(kind, key="t", label=""):
    on = canvas.blank(20, 12)
    bare_trees.draw(on, kind, key, 10, 5, label)
    return ["".join(cell.char for cell in row) for row in on.rows]


@pytest.mark.parametrize("kind", (citrus.CITRUS, *conifers.ALL), ids=lambda kind: kind.name)
@pytest.mark.parametrize("key", ("a", "b", "c"))
def test_every_kinds_bare_tree_stands_on_the_same_ground(kind, key):
    rows = [y for y, line in enumerate(_drawn(kind, key)) if line.strip()]
    assert rows[-1] == 6
    assert _drawn(kind, key, "ada")[7].strip() == "ada"


def test_an_outlined_kind_leaves_a_taller_bare_tree_than_a_round_one():
    tall = {
        kind.name: sum(bool(line.strip()) for line in _drawn(kind))
        for kind in (citrus.CITRUS, conifers.FIR)
    }
    assert tall == {"citrus": 3, "fir": 5}
