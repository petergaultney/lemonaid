from lemonaid.grove.layout import arrange, labels
from lemonaid.grove.tui import keys
from lemonaid.grove.tui.keys import Where, names, step, typing, uses

from ..shared import NOW, block, lemon, tree

TREES = [
    tree(f"wide/tree-{chr(97 + n // 26)}{chr(97 + n % 26)}", lemon(f"claude:t{n}", f"Name{n}"))
    for n in range(27)
]
TREES[-1] = tree("wide/last-tree", lemon("claude:last", "LastAce"), lemon("codex:last2", "LastTwo"))
BLOCKS = (block("wide", "1", *TREES),)
ARRANGEMENT, _ = arrange.arrange(BLOCKS, {"plots": {}, "trees": {}}, NOW)


def _letter(key: str) -> str:
    return ARRANGEMENT.trees[("wide", key)].letter


def press(*typed: str) -> tuple[Where, str]:
    where, channel = Where(), ""
    for key in typed:
        where, channel = step(where, key, BLOCKS, ARRANGEMENT)
    return where, channel


def test_trees_past_the_letters_get_a_comma_letter():
    letters = [_letter(t.key) for t in TREES]
    assert len(set(letters)) == 27
    assert all(labels.is_letter(x) for x in letters)
    assert sum(x.startswith(",") for x in letters) == 3  # 27 trees, 24 letters: l is the lead's


def test_a_comma_and_a_letter_jump_to_the_first_lemon():
    spilled = next(t for t in TREES if _letter(t.key).startswith(","))
    assert press("1", ",", _letter(spilled.key)[1])[1] == spilled.lemons[0].channel


def test_a_comma_waits_for_its_letter():
    where, channel = press("1", ",")
    assert where.comma and not channel and typing(where)
    assert not press("1", ",", "escape")[0].comma


def test_a_comma_letter_names_the_other_lemons_after_a_dot():
    last = TREES[-1]
    spilled = _letter(last.key)
    assert spilled.startswith(",")
    where, _ = press("1", ".", ",", spilled[1])
    assert where.tree == spilled
    assert press("1", ".", ",", spilled[1], "1")[1] == "codex:last2"
    assert names(BLOCKS, ARRANGEMENT)["codex:last2"] == f"1.{spilled}1"


def test_a_comma_is_the_groves_only_in_a_block_with_comma_trees():
    assert uses(Where(block="1"), ",", BLOCKS, ARRANGEMENT)
    assert not uses(Where(block="1"), ",", (block("wide", "1", TREES[0]),), ARRANGEMENT)


def test_a_comma_with_no_block_zoomed_says_so():
    assert step(Where(), ",", BLOCKS, ARRANGEMENT)[0].comma is False
    assert keys.Where().comma is False


def test_a_dot_after_a_comma_keeps_the_comma():
    last = TREES[-1]
    letter = _letter(last.key)[1]
    assert press("1", ",", ".", letter, "1")[1] == "codex:last2"
    assert press("1", ",", ".", "a")[1] == ""  # not the single-letter tree
