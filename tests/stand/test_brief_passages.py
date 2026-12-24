"""Where a passage the brief pane shows is in the brief file (stand/brief_passages.py)."""

import time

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


def test_a_passage_may_run_across_formatting():
    text = "# W\n\nIn a third tab beside *brief* and *chat*: easy to reach.\n"
    block = "In a third tab beside brief and chat: easy to reach."
    start = block.index("beside")

    assert text[
        slice(*brief_passages.span(text, brief_passages.Shown(block, start, start + 22)))
    ] == ("beside *brief* and *chat*:")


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
        (_CHECK, 5, 5, "select the passage"),
    ],
)
def test_what_the_page_doesnt_show_as_one_run_of_text_is_refused(block, start, end, said):
    assert said in _span(block, start, end)


def test_inline_code_can_be_selected_but_not_a_links_address():
    text = "# W\n\nA build: run `build` now with [docs](https://example.org/parser)\n"
    asked = brief_passages.Shown("A build: run build now with docs", 13, 18)
    found = brief_passages.span(text, asked)

    assert found == (text.index("`build") + 1, text.index("` now"))
    assert brief_passages.shown(text, found) == asked
    assert brief_passages.shown(text, (text.index("parser"), text.index("parser") + 6)) is None


_CODE = "def left_open(text: str) -> bool:\n{0}    # say so\n{0}    return text[-1:] != []\n{0}"
_CODE_SHOWN = "def left_open(text: str) -> bool: # say so return text[-1:] != []"


@pytest.mark.parametrize(
    "text",
    [
        f"# W\n\n```python\n{_CODE.format('')}```\n\nafter\n",
        f"# W\n\n- item\n\n  ~~~\n  {_CODE.format('  ')}~~~\n",
        f"# W\n\n> ```\n> {_CODE.format('> ')}```\n",
        f"# W\n\n    {_CODE.format('    ')}\nafter\n",
        f"# W\n\n```\n{_CODE.format('')}",
    ],
    ids=["fence", "in a bullet", "in a quote", "indented", "left open"],
)
@pytest.mark.parametrize("words", ["def left_open(text: str) -> bool:", "say so", "[]", "text"])
def test_words_in_a_code_block_are_found_and_come_back_where_they_were(text, words):
    start = _CODE_SHOWN.index(words)
    asked = brief_passages.Shown(_CODE_SHOWN, start, start + len(words))
    found = brief_passages.span(text, asked)

    assert text[slice(*found)] == words
    assert brief_passages.shown(text, found) == asked


def test_a_word_near_the_end_of_a_long_code_block_is_found_quickly():
    lines = "".join(f"line {i} of the code\n" for i in range(5000))
    text = f"# W\n\n```\n{lines}```\n"
    start = text.index("4999")
    began = time.monotonic()

    found = brief_passages.shown(text, (start, start + 4))

    assert found and found.block[found.start : found.end] == "4999"
    assert time.monotonic() - began < 2  # reading every line for every character takes about 10


def test_a_thread_on_a_code_block_and_its_fences_shows_on_the_code():
    text = "# W\n\nbefore\n\n<!--[x]-->\n<!--[y]-->\n```\none two\n```\n<!--[/y]-->\n\nafter\n"
    start, end = text.index("\n<!--[y]"), text.index("\nafter")

    assert brief_passages.shown(text, (start, end)) == brief_passages.Shown("one two", 0, 7)
    assert brief_passages.shown(text, (text.index("before"), end)) is None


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


@pytest.mark.parametrize("box", ["", "[ ] ", "[x] "])
def test_a_nested_bullet_is_found_with_its_checkbox_left_out(box):
    text = f"# W\n\n- [Pick](https://example.org#a)\n\n  - {box}**Keep the runner API.** Fix it.\n"
    asked = brief_passages.Shown("Keep the runner API. Fix it.", 9, 19)
    found = brief_passages.span(text, asked)

    assert text[slice(*found)] == "runner API"
    assert brief_passages.shown(text, found) == asked
