"""A vault note's comment threads as the stand's page shows them, each on its passage.

A plugin gives the passage a thread marks as a span of the file's text, but the page shows the text
the plugins leave once they take their comments out. So the stand marks every thread's passage in
the file's text, filters that through the plugins as the page's text was, and reads where the marks
landed. A passage whose marks change what the plugins read, as one against a code fence does, is
placed on its own (`note_spans.on_page`). A passage with no place a mark can go has
no place on the page.
"""

import typing as ty
from collections import abc

from ..doc_plugins import document, protocol
from . import note_spans

_FIRST_MARK = 0xE100  # private use, two for each thread
_MOST_MARKED: ty.Final = 1000


class Located(ty.NamedTuple):
    plugin: str
    thread: protocol.Thread
    shown: tuple[int, int] | None  # its passage in the text the page shows, in code points


def _marked(text: str, spans: abc.Sequence[tuple[int, int]]) -> str:
    """*text* with a pair of marks around each of *spans*: the i-th span's are the i-th pair."""
    inserts = sorted(
        (
            (at, order, chr(_FIRST_MARK + 2 * i + side))
            for i, span in enumerate(spans)
            for side, (at, order) in enumerate(((span[0], 1), (span[1], 0)))
        ),
        reverse=True,
    )  # at one place, an end goes before a start, so passages that touch don't overlap
    for at, _, mark in inserts:
        text = text[:at] + mark + text[at:]
    return text


def _landed(filtered: str, count: int) -> list[tuple[int, int] | None]:
    """Where each of *count* pairs of marks is in *filtered*, as a span of it without the marks."""
    seen: dict[int, int] = {}
    removed = 0
    for i, ch in enumerate(filtered):
        if _FIRST_MARK <= ord(ch) < _FIRST_MARK + 2 * count:
            seen.setdefault(ord(ch) - _FIRST_MARK, i - removed)
            removed += 1
    pairs = [(seen.get(2 * i), seen.get(2 * i + 1)) for i in range(count)]
    return [(s, e) if s is not None and e is not None and s <= e else None for s, e in pairs]


def placed(
    text: str,
    shown: str,
    spans: abc.Sequence[tuple[int, int]],
    filtered: abc.Callable[[str], str | None],
) -> list[tuple[int, int] | None]:
    """Where each of *spans* of *text* is in *shown*, which *filtered* makes of it. When the marks
    of all of them change what it makes, each half is tried apart, down to the spans that do."""
    marks = dict.fromkeys(range(_FIRST_MARK, _FIRST_MARK + 2 * len(spans)))
    marked = filtered(_marked(text, spans)) if spans else None
    if marked is not None and marked.translate(marks) == shown.translate(marks):
        return _landed(marked, len(spans))

    if len(spans) > 1:
        half = len(spans) // 2
        return [
            *placed(text, shown, spans[:half], filtered),
            *placed(text, shown, spans[half:], filtered),
        ]
    land = note_spans.landing(text, shown, filtered)
    return [note_spans.on_page(land, *span) for span in spans]


def located(
    readings: abc.Iterable[document.PluginReading],
    place: abc.Callable[[tuple[tuple[int, int], ...]], abc.Sequence[tuple[int, int] | None]],
    text: str,
) -> list[Located]:
    """Each thread in *readings* of *text*, with its passage where *place* puts it (`placed`)."""
    found = [(r.plugin, t) for r in readings for t in r.reading.threads]
    spans = [(i, t.span) for i, (_, t) in enumerate(found) if t.span and t.span[1] <= len(text)][
        :_MOST_MARKED
    ]
    shown = dict(zip((i for i, _ in spans), place(tuple(s for _, s in spans)), strict=True))
    return [Located(plugin, t, shown.get(i)) for i, (plugin, t) in enumerate(found)]


def thread_id(plugin: str, key: str) -> str:
    return f"{plugin}:{key}"


def for_page(found: abc.Iterable[Located]) -> list[dict]:
    """The threads as the page's comment panel takes them: an id that names the plugin, so a
    reply goes back to it, and each comment, or the thread's text when the plugin gives none."""
    return [
        {
            "id": thread_id(each.plugin, each.thread.key),
            "plugin": each.plugin,
            "span": list(each.shown) if each.shown else None,
            "resolved": each.thread.resolved,
            "resolvable": each.thread.resolvable,
            "comments": [
                {"author": s.author, "at": s.at, "by": "lemon" if s.lemon else "", "body": s.body}
                for s in each.thread.comments
                or (protocol.Said(each.thread.last, "", False, each.thread.text),)
            ],
        }
        for each in found
    ]
