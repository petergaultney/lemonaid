"""Where a passage a person selected in a vault note, as the stand's page shows it, is in the note's
file. The page shows the text the document plugins leave once they take their comments out, so the
span it sends is in that text, counted in code points. The span must hold the passage and show as
text when the note is rendered. Its place in the file is the one copy of the passage that, marked
and filtered as the page's text was, gives the page's text with that same span marked."""

import re
import typing as ty
from collections import abc

from . import visible

UNMAPPED = "that passage isn't where the page found it in the note: open it again and select it"
_FRONTMATTER = re.compile(r"---\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)")  # as vault_reader.js
_MOST_COPIES: ty.Final = 50
_EDGES: ty.Final = 3  # most markup characters a span takes in at each end
# Inline markup the rendered page doesn't show: emphasis, code and strikethrough marks, a link's
# opening bracket, and its closing bracket and address. As vault_comments.js.
_MARKUP_CHARS = "*_~`["
_LINK_CLOSE = r"\]\([^()\s]*\)"


def _loose(text: str) -> str:
    """A pattern for *text* with any run of whitespace in it matching any other."""
    return r"\s+".join(re.escape(word) for word in text.split())


def _gap(following: str) -> str:
    """Markup that may come before the character *following*, leaving that character to it: no
    character of the gap can also be *following*, so a match has one way through."""
    chars = "".join(c for c in _MARKUP_CHARS if c != following)
    link = "" if following == "]" else f"|{_LINK_CLOSE}"
    return f"(?:[{re.escape(chars)}]{link})*"


def _written(text: str) -> str:
    """A pattern for *text* as Markdown may write it: _loose, with inline markup allowed between
    any two of its characters."""
    parts = []
    for at_word, word in enumerate(text.split()):
        if at_word:
            parts.append(_gap(" ") + r"\s+")
        for at, char in enumerate(word):
            parts.extend([_gap(char)] if at_word or at else [])
            parts.append(re.escape(char))
    return "".join(parts)


def _edged(text: str, start: int, end: int) -> abc.Iterator[tuple[int, int]]:
    """*start* to *end*, then that span taking in markup characters around it, fewest first."""
    before = min(_EDGES, start - len(text[:start].rstrip("*_~`")))
    after = min(_EDGES, len(text[end:]) - len(text[end:].lstrip("*_~`")))
    pairs = ((back, on) for back in range(before + 1) for on in range(after + 1))
    for back, on in sorted(pairs, key=sum):
        yield start - back, end + on


def _marked(text: str, start: int, end: int, marks: tuple[str, str]) -> str:
    return text[:start] + marks[0] + text[start:end] + marks[1] + text[end:]


def _shown(shown: str, written: str, pattern: str, start: object, end: object) -> bool:
    if not isinstance(start, int) or not isinstance(end, int):
        return False

    after = m.end() if (m := _FRONTMATTER.match(shown)) else 0
    edge = f"[*_~`]{{0,{_EDGES}}}"
    return (
        after <= start < end <= len(shown)
        and re.fullmatch(f"{edge}{written}{edge}", shown[start:end]) is not None
        and visible.shows(shown[after:], start - after, end - after, pattern)
    )


def in_file(
    text: str,
    shown: str,
    quote: str,
    start: object,
    end: object,
    filtered: abc.Callable[[str], str | None],
) -> tuple[int, int] | str:
    """The span of the file's *text* that the span *start* to *end* of *shown*, the text the page
    showed, is; or why it can't be told. *filtered* takes a text to the one the page would show."""
    pattern = _loose(quote)
    if not pattern:
        return "select the passage to comment on"
    written = _written(quote)
    if not _shown(shown, written, pattern, start, end):
        return UNMAPPED

    copies = [m.span() for m in re.finditer(written, text)]
    if len(copies) > _MOST_COPIES:
        return "that passage is in the note too many times to place: select more of it"

    marks = visible.fresh_marks(text, shown)
    expected = _marked(shown, ty.cast(int, start), ty.cast(int, end), marks)
    found = {
        span
        for copy in copies
        for span in _edged(text, *copy)
        if filtered(_marked(text, *span, marks)) == expected
    }
    return found.pop() if len(found) == 1 else UNMAPPED
