"""A vault note's threads placed on the text the page shows (stand/note_threads.py)."""

import re

from lemonaid.doc_plugins import document, protocol
from lemonaid.stand import note_threads


def _reading(*spans: tuple[int, int] | None) -> list[document.PluginReading]:
    threads = tuple(
        protocol.Thread(f"t{i}", "Ada", False, "why?", "why?", span) for i, span in enumerate(spans)
    )
    return [document.PluginReading("marj", protocol.Reading(threads, (), True))]


def _without_comments(text: str) -> str:
    return re.sub(r"\{>>[^<]*<<\}", "", text)


def test_a_passage_moves_by_the_comments_taken_out_before_it():
    text = "one {>>Ada: hm<<}two three"
    [first] = note_threads.located(_reading((17, 20)), _without_comments, text)

    assert first.shown == (4, 7)
    assert _without_comments(text)[4:7] == "two"


def test_passages_that_touch_or_nest_keep_their_own_spans():
    found = note_threads.located(_reading((0, 3), (3, 7), (0, 7)), _without_comments, "abc defg")

    assert [f.shown for f in found] == [(0, 3), (3, 7), (0, 7)]


def test_a_passage_the_filter_drops_or_a_thread_without_one_has_no_place():
    def drops_marks(text: str) -> str:
        return text.replace("\ue100", "")

    found = note_threads.located(_reading((0, 3), None, (2, 99)), drops_marks, "abc")

    assert [f.shown for f in found] == [None, None, None]


def test_a_failed_filter_places_nothing():
    found = note_threads.located(_reading((0, 3)), lambda _: None, "abc")

    assert [f.shown for f in found] == [None]


def test_the_page_gets_each_comment_or_the_threads_text_when_the_plugin_gives_none():
    said = protocol.Said("Mo (Author)", "2026-12-17T20:00:00Z", True, "because")
    found = [
        note_threads.Located(
            "marj", protocol.Thread("a", "Mo", False, "x", "x", (1, 2), (said,), True), (0, 1)
        ),
        note_threads.Located("fake", protocol.Thread("b", "Ada", True, "Ada: why?", "why"), None),
    ]

    assert note_threads.for_page(found) == [
        {
            "id": "marj:a",
            "plugin": "marj",
            "span": [0, 1],
            "resolved": True,
            "comments": [
                {
                    "author": "Mo (Author)",
                    "at": "2026-12-17T20:00:00Z",
                    "by": "lemon",
                    "body": "because",
                }
            ],
        },
        {
            "id": "fake:b",
            "plugin": "fake",
            "span": None,
            "resolved": False,
            "comments": [{"author": "Ada", "at": "", "by": "", "body": "Ada: why?"}],
        },
    ]
