"""Where a passage selected in a note as the page shows it is in the file (stand/note_spans.py)."""

import time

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
    assert _in_file(text, "ship it", 4, 13) == (4, 13)
    assert _in_file(text, "ship it", 20, 27) == (20, 27)


def test_a_selection_ending_in_code_takes_in_the_whole_code_span():
    text = "a harness `resumable(row)`, all\n"

    assert _in_file(text, "harness resumable(row)", 2, 26) == (2, 26)
    assert _in_file(text, "harness resumable(row)", 2, 25) == note_spans.UNMAPPED


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("plus a `reach` operation\n", "plus a reach operation"),
        ("see **the** _new_ plan\n", "see the new plan"),
        ("read [the plan](https://example.test/plan) first\n", "read the plan first"),
        ("all in [#831](https://example.test/831), as proposed\n", "all in #831, as proposed"),
    ],
)
def test_a_selection_across_inline_markup_is_found_whole(text, quote):
    end = len(text) - 1

    assert _in_file(text, quote, 0, end) == (0, end)


@pytest.mark.parametrize(
    ("text", "quote", "start", "end"),
    [
        ("[plan](https://example.test/p)\n", "plan", 1, 5),
        ("see **two words**\n", "two words", 6, 15),
        ("snake_case\n", "case", 6, 10),
        ("~~done~~\n", "done", 2, 6),
    ],
)
def test_a_selection_within_markup_stays_within_it(text, quote, start, end):
    assert _in_file(text, quote, start, end) == (start, end)


@pytest.mark.parametrize(
    ("text", "quote", "start", "end"),
    [
        ("run `ship it`\n", "run ship", 0, 9),
        ("see **two words**\n", "see two", 0, 9),
        ("see **two words**\n", "see two", 0, 7),
        ("[plan](https://example.test/p) now\n", "plan now", 1, 34),
    ],
)
def test_a_selection_crossing_one_edge_of_markup_is_refused(text, quote, start, end):
    assert _in_file(text, quote, start, end) == note_spans.UNMAPPED


def test_a_selection_is_never_placed_in_a_reference_links_label():
    text = "[go][a**b**c] - abc\n\n[a**b**c]: https://example.org\n"

    assert _in_file(text, "abc", 16, 19) == (16, 19)
    assert _in_file(text, "abc", 5, 12) == note_spans.UNMAPPED


def test_marker_characters_already_in_the_note_cant_place_a_span_in_an_address():
    text = "&#xE000;abc&#xE001; &#xE002;abc&#xE003; [go](a**b**c)\n"
    start = text.index("a**b**c")

    assert _in_file(text, "abc", start, start + 7) == note_spans.UNMAPPED


def test_a_near_miss_before_the_passage_doesnt_slow_the_search():
    text = "a_" * 40 + "y\n\n" + "a" * 40 + "x\n"
    start = text.index("a" * 40 + "x")
    began = time.monotonic()

    assert _in_file(text, "a" * 40 + "x", start, start + 41) == (start, start + 41)
    assert time.monotonic() - began < 0.5


def test_a_selection_across_markup_still_needs_the_words_it_shows():
    assert _in_file(
        "read [the plan](https://example.test/plan) first\n", "read the first", 0, 47
    ) == (note_spans.UNMAPPED)


def test_a_passage_in_the_note_too_often_asks_for_more_of_it():
    assert "select more of it" in _in_file("go " * 51, "go", 0, 2)


def test_a_blank_selection_asks_for_one():
    assert _in_file("yes\n", " ", 0, 1) == "select the passage to comment on"
