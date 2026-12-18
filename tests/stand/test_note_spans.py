"""Where a passage selected in a note as the page shows it is in the file (stand/note_spans.py)."""

import pytest

from lemonaid.stand import note_spans


def _unfiltered(text: str) -> str:
    return text


def _without_comments(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("%% "))


def _in_file(text, quote, start, end, filtered=_unfiltered):
    return note_spans.in_file(text, filtered(text), quote, start, end, filtered)


def test_a_selection_is_found_across_a_line_break():
    assert _in_file("ship it\non Friday\n", "it on Friday", 5, 17) == (5, 17)


def test_offsets_count_code_points():
    text = "\N{LEMON}\N{LEMON}\N{LEMON} go go\n"

    assert _in_file(text, "go", 4, 6) == (4, 6)
    assert _in_file(text, "go", 7, 9) == (7, 9)


def test_a_span_of_the_shown_text_maps_past_the_comments_the_page_left_out():
    text = "first\n%% Bo: later\nlater\n"

    assert _in_file(text, "later", 6, 11, _without_comments) == (19, 24)


@pytest.mark.parametrize(
    ("text", "quote", "start", "end"),
    [
        ("**plan**ning [details](planning)\n", "planning", 23, 31),
        ('[details](planning "the planning")\n', "planning", 10, 18),
        ("[x]: planning\n\nok\n", "planning", 5, 13),
        ("---\ntitle: yes\n---\nyes\n", "yes", 11, 14),
        ("yes\n", "yes", 0, 99),
        ("yes\n", "yes", "0", 3),
        ("yes and no\n", "yes", 4, 7),
    ],
)
def test_a_span_that_doesnt_show_the_passage_is_refused(text, quote, start, end):
    assert _in_file(text, quote, start, end) == note_spans.UNMAPPED


def test_a_span_in_code_or_raw_html_shows_and_is_found():
    text = "run `ship it` or <b>ship it</b>\n"

    assert _in_file(text, "ship it", 5, 12) == (5, 12)
    assert _in_file(text, "ship it", 20, 27) == (20, 27)


def test_a_passage_in_the_note_too_often_asks_for_more_of_it():
    assert "select more of it" in _in_file("go " * 51, "go", 0, 2)


def test_a_blank_selection_asks_for_one():
    assert _in_file("yes\n", " ", 0, 1) == "select the passage to comment on"
