"""Where a passage the brief pane shows is in the brief file (stand/brief_passages.py)."""

import pytest

from lemonaid.stand import brief_passages

_TEXT = (
    "---\ntype: Brief\nnote: the parser\n---\n# Worker\n\n"
    "Check the **parser**. Replace the parser.\n\n"
    "- go go go\n"
    "- Run `build` now with [docs](https://example.org/parser)\n"
    "- Run `build` now with [docs](https://example.org/parser)\n\n"
    "```\nthe tokenizer\n```\n\n"
    "- <wbr><!--[marj:x] wbr-->the tokenizer still needs<!--[/marj:x]--> a pass\n"
)
_CHECK = "Check the parser. Replace the parser."


def _span(block: str, start: int, end: int) -> tuple[int, int] | str:
    return brief_passages.span(_TEXT, brief_passages.Shown(block, start, end))


def test_the_copy_selected_is_the_one_commented_on():
    second = _CHECK.rindex("the parser")

    assert _TEXT[slice(*_span(_CHECK, second, second + 10))] == "the parser"
    assert _span(_CHECK, second, second + 10)[0] == _TEXT.rindex("the parser.")


def test_a_passage_may_run_across_formatting_but_not_start_in_code():
    text = "# W\n\nIn a third tab beside *brief* and *chat*: easy to reach.\n"
    block = "In a third tab beside brief and chat: easy to reach."
    start = block.index("beside")

    assert text[
        slice(*brief_passages.span(text, brief_passages.Shown(block, start, start + 22)))
    ] == ("beside *brief* and *chat*:")
    assert "not on code" in brief_passages.span(
        "# W\n\nRun `build` now\n", brief_passages.Shown("Run build now", 4, 9)
    )


def test_overlapping_copies_are_told_apart():
    first, second = _span("go go go", 0, 5), _span("go go go", 3, 8)

    assert (_TEXT[slice(*first)], _TEXT[slice(*second)]) == ("go go", "go go")
    assert second[0] == first[0] + 3


def test_a_passage_comes_back_where_the_page_shows_it():
    start, end = _span("the tokenizer still needs a pass", 4, 13)

    assert brief_passages.shown(_TEXT, (start, end)) == brief_passages.Shown(
        "the tokenizer still needs a pass", 4, 13
    )


@pytest.mark.parametrize(
    ("block", "start", "end", "said"),
    [
        ("Run build now with docs", 4, 9, "more than once"),
        ("type: Brief note: the parser", 0, 4, "isn't in the brief"),
        ("the tokenizer", 0, 13, "isn't in the brief"),  # only in a code block
        (_CHECK, 5, 5, "select the passage"),
    ],
)
def test_what_the_page_doesnt_show_as_one_run_of_text_is_refused(block, start, end, said):
    assert said in _span(block, start, end)


def test_code_and_a_links_address_are_not_plain_text():
    text = "# W\n\nRun `build` now with [docs](https://example.org/parser)\n"
    block = "Run build now with docs"

    assert "not on code" in brief_passages.span(text, brief_passages.Shown(block, 4, 9))
    assert brief_passages.shown(text, (text.index("parser"), text.index("parser") + 6)) is None


def test_offsets_count_characters_not_utf16_units():
    text = "# W\n\n🍋 abcdef\n"

    assert text[slice(*brief_passages.span(text, brief_passages.Shown("🍋 abcdef", 2, 5)))] == "abc"


def test_a_table_cell_is_a_block_of_its_own():
    text = "# W\n\n| A |\n|---|\n| Alpha |\n\nAlpha beta\n"

    assert text[slice(*brief_passages.span(text, brief_passages.Shown("Alpha", 0, 5)))] == "Alpha"
    assert brief_passages.span(text, brief_passages.Shown("Alpha", 0, 5))[0] == text.index(
        "Alpha |"
    )
    assert "more than once" in brief_passages.span(
        text + "\nAlpha\n", brief_passages.Shown("Alpha", 0, 5)
    )
