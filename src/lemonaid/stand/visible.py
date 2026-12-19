"""Whether a span of a Markdown note shows as text when the note is rendered, so a comment
anchored there can't land in a link's address or other markup a reader never sees, or split code,
emphasis or a link it only partly covers."""

import html.parser
import re
from collections import abc

import markdown_it

_VOID = frozenset({"br", "hr", "img", "input", "wbr"})
_PRIVATE = range(0xE000, 0xF900)


class _Text(html.parser.HTMLParser):
    """The text of rendered HTML, and the elements open where each of *marks* appears in it."""

    def __init__(self, marks: abc.Iterable[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.marks = frozenset(marks)
        self.open: list[tuple[str, int]] = []
        self.within: dict[str, tuple[tuple[str, int], ...]] = {}
        self._made = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag not in _VOID:
            self._made += 1
            self.open.append((tag, self._made))

    def handle_endtag(self, tag: str) -> None:
        for at in range(len(self.open) - 1, -1, -1):
            if self.open[at][0] == tag:
                del self.open[at:]
                return

    def handle_data(self, data: str) -> None:
        self.parts.append(data)
        for mark in self.marks.intersection(data):
            self.within[mark] = tuple(self.open)


def _parsed(markdown: str, marks: abc.Iterable[str] = ()) -> _Text:
    # raw HTML shows as text, as the stand's page shows it; GFM tables and strikethrough, as it does
    parser = _Text(marks)
    parser.feed(
        markdown_it.MarkdownIt("commonmark", {"html": False})
        .enable(["table", "strikethrough"])
        .render(markdown)
    )
    parser.close()
    return parser


def fresh_marks(*texts: str) -> tuple[str, str]:
    """Two private-use characters in none of *texts*, to mark a span with."""
    used = set().union(*texts)
    free = (chr(point) for point in _PRIVATE if chr(point) not in used)
    return next(free), next(free)


def shows(text: str, start: int, end: int, pattern: str) -> bool:
    """Whether text[start:end], rendered with the rest of *text*, shows whole as text that
    matches *pattern*, starting and ending within the same elements. Marking the span must leave
    the rest of the note's text as it was: a span whose marks change how the note parses, as in a
    reference link's label, is not one a reader sees."""
    plain = "".join(_parsed(text).parts)
    marks = fresh_marks(text, plain)
    parsed = _parsed(text[:start] + marks[0] + text[start:end] + marks[1] + text[end:], marks)
    seen = "".join(parsed.parts)
    opened, closed = seen.find(marks[0]), seen.find(marks[1])
    return (
        0 <= opened < closed
        and seen.replace(marks[0], "").replace(marks[1], "") == plain
        and seen.count(marks[0]) == seen.count(marks[1]) == 1
        and parsed.within.get(marks[0]) == parsed.within.get(marks[1])
        and re.fullmatch(pattern, seen[opened + 1 : closed]) is not None
    )
