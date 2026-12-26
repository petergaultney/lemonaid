"""A vault note's threads placed on the text the page shows (stand/note_threads.py)."""

import re

from lemonaid.doc_plugins import document, protocol
from lemonaid.stand import note_threads


def _reading(*spans: tuple[int, int] | None) -> list[document.PluginReading]:
    threads = tuple(
        protocol.Thread(f"t{i}", "Ada", False, "why?", "why?", span) for i, span in enumerate(spans)
    )
    return [document.PluginReading("marj", protocol.Reading(threads, (), True))]


def _located(readings, filtered, text) -> list[note_threads.Located]:
    shown = filtered(text) or ""
    return note_threads.located(
        readings, lambda spans: note_threads.placed(text, shown, spans, filtered), text
    )


def _without_comments(text: str) -> str:
    return re.sub(r"\{>>[^<]*<<\}", "", text)


def test_a_passage_moves_by_the_comments_taken_out_before_it():
    text = "one {>>Ada: hm<<}two three"
    [first] = _located(_reading((17, 20)), _without_comments, text)

    assert first.shown == (4, 7)
    assert _without_comments(text)[4:7] == "two"


def test_passages_that_touch_or_nest_keep_their_own_spans():
    found = _located(_reading((0, 3), (3, 7), (0, 7)), _without_comments, "abc defg")

    assert [f.shown for f in found] == [(0, 3), (3, 7), (0, 7)]


def test_a_passage_the_filter_drops_or_a_thread_without_one_has_no_place():
    def drops_marks(text: str) -> str:
        return text.replace("\ue100", "")

    found = _located(_reading((0, 3), None, (2, 99)), drops_marks, "abc")

    assert [f.shown for f in found] == [None, None, None]


def _without_fenced_comments(text: str) -> str:
    """Comments taken out as a plugin that reads Markdown does: not in a code fence, which a mark
    beside its backticks stops being one."""
    kept, fenced = [], False
    for line in text.splitlines(keepends=True):
        if not fenced and line.startswith("%% "):
            continue
        fenced ^= line.rstrip("\n").rstrip("abcdefgh").strip() == "```" and line[0] == "`"
        kept.append(line)
    return "".join(kept)


def test_a_passage_that_is_a_whole_code_block_moves_no_other_passage():
    text = "%% Bo: a\n```\ncode\n```\n%% Bo: b\nthen words\n%% Bo: c\nlast ones\n"
    shown = _without_fenced_comments(text)
    spans = [
        (text.index("```"), text.index("%% Bo: b")),
        (text.index("words"), text.index("words") + 5),
        (text.index("ones"), text.index("ones") + 4),
    ]

    found = _located(_reading(*spans), _without_fenced_comments, text)

    assert [shown[slice(*f.shown)].strip("`\n") for f in found] == ["code", "words", "ones"]


def test_one_unsafe_passage_among_many_costs_few_filterings():
    text = "```\ncode\n```\n" + "word \n" * 100
    spans = [(0, 13), *((13 + 6 * i, 17 + 6 * i) for i in range(100))]
    asked = []

    def counted(marked: str) -> str:
        asked.append(marked)
        return _without_fenced_comments(marked).replace("\ue100```", "```")

    _located(_reading(*spans), counted, text)

    assert len(asked) < 30


def test_a_failed_filter_places_nothing():
    found = _located(_reading((0, 3)), lambda _: None, "abc")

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
            "resolvable": False,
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
            "resolvable": False,
            "comments": [{"author": "Ada", "at": "", "by": "", "body": "Ada: why?"}],
        },
    ]
