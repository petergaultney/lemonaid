"""Where a selected passage is once its note has changed (stand/note_rebase.py)."""

import pytest

from lemonaid.stand import note_rebase

_OLD = "# Plan\n\nWe write first.\n\nThen we write again, slowly.\n\nDone.\n"


def _moved(new: str, before: str, passage: str) -> str | None:
    """*new* with the passage found in brackets, for the copy of *passage* after *before*."""
    start = _OLD.index(before) + len(before)
    assert _OLD[start:].startswith(passage)
    found = note_rebase.moved(_OLD, new, start, start + len(passage))
    return found and f"{new[: found[0]]}[{new[slice(*found)]}]{new[found[1] :]}"


def test_an_edit_elsewhere_moves_the_passage_with_its_line():
    new = _OLD.replace("# Plan\n", "# The write plan\n\nTo write.\n")

    assert "Then we [write] again" in _moved(new, "Then we ", "write")


def test_an_edit_in_its_line_keeps_the_same_copy():
    new = _OLD.replace("Then we write again, slowly.", "Later we write again, and write slowly.")

    assert "Later we [write] again, and write" in _moved(new, "Then we ", "write")


def test_a_paragraph_moved_elsewhere_takes_the_passage_along():
    new = "Then we write again, slowly.\n\n" + _OLD.replace("Then we write again, slowly.\n\n", "")

    assert "write again, [slowly]." in _moved(new, "again, ", "slowly")


@pytest.mark.parametrize(
    "new",
    [
        _OLD.replace("Then we write again, slowly.\n\n", ""),
        _OLD.replace("we write again", "we wrote again"),
    ],
)
def test_a_passage_that_is_gone_is_never_another_copy_of_it(new):
    assert _moved(new, "Then we ", "write") is None


@pytest.mark.parametrize(
    ("old", "new", "at"),
    [
        ("Please buy the red car and the red boat\n", "Please buy the red boat\n", 0),
        ("Please buy the red car and the red boat\n", "Please buy the red car\n", 1),
        ("- red\n- red\n", "- red\n", 0),
        ("- red\n- red\n", "- red\n", 1),
        ("- red\n- red", "- red", 0),
        ("- red\n- red", "- red", 1),
        ("- red\n- red", "- red\n", 1),
        ("- red\r\n- red", "- red", 0),
        ("- red\r\n- red", "- red", 1),
        ("- red\r\n- red", "- red\r\n", 1),
        ("red car\n", "car red\n", 0),
        ("the red car\nthe red boat\n", "the red ship\n", 0),
        ("the red car\n\nend\n", "end\n\na red boat\n", 0),
    ],
)
def test_a_copy_that_might_be_another_is_refused(old, new, at):
    start = [i for i in range(len(old)) if old.startswith("red", i)][at]

    assert note_rebase.moved(old, new, start, start + 3) is None


def test_a_passage_across_lines_moves_with_them():
    start, end = _OLD.index("first"), _OLD.index("again") + 5
    new = "New\n\n" + _OLD

    assert note_rebase.moved(_OLD, new, start, end) == (start + 5, end + 5)
