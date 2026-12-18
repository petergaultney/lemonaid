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
_MARKS = ("\ue002", "\ue003")
_MOST_COPIES: ty.Final = 50


def _loose(text: str) -> str:
    """A pattern for *text* with any run of whitespace in it matching any other."""
    return r"\s+".join(re.escape(word) for word in text.split())


def _marked(text: str, start: int, end: int) -> str:
    return text[:start] + _MARKS[0] + text[start:end] + _MARKS[1] + text[end:]


def _shown(shown: str, pattern: str, start: object, end: object) -> bool:
    if not isinstance(start, int) or not isinstance(end, int):
        return False

    after = m.end() if (m := _FRONTMATTER.match(shown)) else 0
    return (
        after <= start < end <= len(shown)
        and re.fullmatch(pattern, shown[start:end]) is not None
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
    if not _shown(shown, pattern, start, end):
        return UNMAPPED

    copies = [m.span() for m in re.finditer(pattern, text)]
    if len(copies) > _MOST_COPIES:
        return "that passage is in the note too many times to place: select more of it"

    expected = _marked(shown, ty.cast(int, start), ty.cast(int, end))
    found = [span for span in copies if filtered(_marked(text, *span)) == expected]
    return found[0] if len(found) == 1 else UNMAPPED
