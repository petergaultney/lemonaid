"""Where a span of a vault note's file is in the text the stand's page shows, and back.

The page shows the text the document plugins leave once they take their comments out, and a plugin
says only what that text is, not what it removed. So a place in the file is found by putting a mark
there and seeing where the mark comes out. A mark counts only if the rest of the text comes out as
it did without it: one put against a code fence or a comment changes how a plugin reads the note.
"""

import re
import typing as ty
from collections import abc

UNMAPPED = "that passage can't be placed in the note's file: select a little more or less of it"
BLANK = "select the passage to comment on"
_PRIVATE = range(0xE000, 0xF900)
_WORD: ty.Final = 24  # characters of a word looked for whole, before its one character is

Landing = abc.Callable[[int], int | None]


def landing(text: str, shown: str, filtered: abc.Callable[[str], str | None]) -> Landing:
    """A function from a position in *text* to its position in *shown*, which *filtered* makes of
    *text*; None where a mark can't be put."""
    used = set(text)
    mark = next(chr(point) for point in _PRIVATE if chr(point) not in used)
    known: dict[int, int | None] = {}

    def land(at: int) -> int | None:
        if at not in known:
            seen = filtered(text[:at] + mark + text[at:])
            fits = seen is not None and seen.replace(mark, "", 1) == shown
            known[at] = seen.index(mark) if seen is not None and fits and mark in seen else None
        return known[at]

    return land


def _landing_on(land: Landing, places: abc.Sequence[int], target: int) -> int | None:
    """The one of *places*, in order, that lands on *target*. Places land in the order they are in,
    so half are ruled out by each that lands."""
    low, high = 0, len(places)
    while low < high:
        middle = (low + high) // 2
        nearest = sorted(range(low, high), key=lambda i: abs(i - middle))
        tried = next(((i, at) for i in nearest if (at := land(places[i])) is not None), None)
        if tried is None:
            return None

        i, at = tried
        if at == target:
            return places[i]

        low, high = (i + 1, high) if at < target else (low, i)
    return None


def _character(land: Landing, text: str, shown: str, at: int) -> int | None:
    """Where in *text* the character `shown[at]` is."""
    word = ty.cast(re.Match[str], re.compile(rf"\w{{0,{_WORD}}}").match(shown, at)).group()
    for looked_for in dict.fromkeys((word or shown[at], shown[at])):
        places = [m.start() for m in re.finditer(f"(?={re.escape(looked_for)})", text)]
        found = _landing_on(land, places, at)
        if found is not None:
            return found

    return None


def in_file(
    text: str,
    shown: str,
    start: object,
    end: object,
    filtered: abc.Callable[[str], str | None],
) -> tuple[int, int] | str:
    """The span of the file's *text* that the span *start* to *end* of *shown*, the text the page
    showed, is; or why it can't be told. *filtered* takes a text to the one the page would show."""
    if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(shown):
        return UNMAPPED

    passage = shown[start:end]
    if not passage.strip():
        return BLANK

    start += len(passage) - len(passage.lstrip())
    end -= len(passage) - len(passage.rstrip())
    land = landing(text, shown, filtered)
    first = _character(land, text, shown, start)
    last = _character(land, text, shown, end - 1)
    return UNMAPPED if first is None or last is None else (first, last + 1)


def on_page(land: Landing, start: int, end: int) -> tuple[int, int] | None:
    """Where the span *start* to *end* of the file is in the text the page shows, each end moved in
    to the first place a mark can be put."""
    first = next((at for p in range(start, end + 1) if (at := land(p)) is not None), None)
    if first is None:
        return None

    last = next((at for p in range(end, start - 1, -1) if (at := land(p)) is not None), None)
    return (first, last) if last is not None and first <= last else None
