"""Whether a span of a Markdown note shows as text when the note is rendered, so a comment
anchored there can't land in a link's address or other markup a reader never sees."""

import html.parser
import re

import markdown_it

_MARKS = ("\ue000", "\ue001")


class _Text(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _shown(markdown: str) -> str:
    # raw HTML shows as text, as the stand's page shows it
    parser = _Text()
    parser.feed(
        markdown_it.MarkdownIt("commonmark", {"html": False}).enable("table").render(markdown)
    )
    parser.close()
    return "".join(parser.parts)


def shows(text: str, start: int, end: int, pattern: str) -> bool:
    """Whether text[start:end], rendered with the rest of *text*, shows whole as text that
    matches *pattern*."""
    seen = _shown(text[:start] + _MARKS[0] + text[start:end] + _MARKS[1] + text[end:])
    opened, closed = seen.find(_MARKS[0]), seen.find(_MARKS[1])
    return 0 <= opened < closed and re.fullmatch(pattern, seen[opened + 1 : closed]) is not None
