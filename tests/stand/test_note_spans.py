"""Where a passage selected in a note as the page shows it is in the file (stand/note_spans.py)."""

import pytest

from lemonaid.stand import note_spans


def _without_comments(text: str) -> str:
    """Comments are `{...}`, but not in code, as a plugin that reads Markdown takes them out."""
    kept, depth, code = [], 0, False
    for char in text:
        code ^= char == "`"
        depth += char == "{" and not code
        if not depth:
            kept.append(char)
        depth -= char == "}" and not code
    return "".join(kept)


def _in_file(text: str, start: object, end: object):
    return note_spans.in_file(text, _without_comments(text), start, end, _without_comments)


@pytest.mark.parametrize(
    ("text", "passage", "nth"),
    [
        ("ship it\non Friday\n", "it\non Friday", 0),
        ("\N{LEMON}\N{LEMON} go go\n", "go", 1),
        ("first {Bo: later}\nlater\n", "later", 0),
        ("run `write(x)` to write\n", "write", 0),
        ("run `write(x)` to write\n", "write", 1),
        ("see `a {b} c` {why?}and b\n", "b", 1),
        ("{one}{two}word{end} more\n", "word", 0),
        ("| a | b |\n|---|---|\n| c {hm}| b |\n", "b", 1),
        ("the word " * 200 + "\n", "word", 137),
    ],
)
def test_the_copy_selected_is_the_one_found(text, passage, nth):
    shown = _without_comments(text)
    start = -1
    for _ in range(nth + 1):
        start = shown.index(passage, start + 1)

    found = _in_file(text, start, start + len(passage))

    assert text[slice(*found)] == passage
    assert _without_comments(text[: found[0]]) == shown[:start]


def test_a_passage_a_comment_marks_part_of_is_found_whole():
    text = "With {why?}`by name`{end}, every call\n"

    assert text[slice(*_in_file(text, 0, 21))] == "With {why?}`by name`{end}, every"


def test_spaces_at_the_ends_of_a_selection_are_left_out():
    assert _in_file("one two three\n", 3, 8) == (4, 7)


@pytest.mark.parametrize(("start", "end"), [(0, 99), ("0", 3), (3, 3), (None, None), (-1, 2)])
def test_a_span_not_in_the_text_is_refused(start, end):
    assert _in_file("yes\n", start, end) == note_spans.UNMAPPED


def test_a_blank_selection_asks_for_one():
    assert _in_file("yes  \n", 3, 5) == note_spans.BLANK
