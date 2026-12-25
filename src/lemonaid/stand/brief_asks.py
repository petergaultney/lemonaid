"""The sections of vault notes that a brief's page draws in the brief.

A Needs bullet that links to a heading shows the section under it (`brief/linked_asks.py`), so
words a person selects there are in that note and not in the brief. Each drawing of the brief says
which blocks came from which section (`drawn`), and a comment says which its words were in. The
stand looks for them again in the sections the brief shows when the comment arrives, and a comment
there is one on the note, with every check a comment on a note gets (vault_comments).
"""

import functools
import typing as ty
from collections import abc
from pathlib import Path

from ..brief import invisible, linked_asks, needs_bullets, now, status
from ..doc_plugins import document
from ..plugins.command import Plugins
from ..threads import reading, record
from . import brief_passages, vault_notes


class _Section(ty.NamedTuple):
    note: vault_notes.Note
    path: Path
    raw: str  # the note's file, with its comments
    heading: str

    @property
    def id(self) -> str:
        return f"{self.note.vault}/{self.note.file}#{self.heading}"


class Ask(ty.NamedTuple):
    id: str  # the section's
    note: vault_notes.Note
    read: dict  # the note as vault_notes.read gives it
    start: int  # where the section is in its text
    end: int

    @property
    def text(self) -> str:
        return self.read["text"][self.start : self.end]


def _note(path: Path, roots: tuple[Path, ...]) -> vault_notes.Note | None:
    for root in roots:
        try:
            within = path.resolve().relative_to(root.expanduser().resolve())
        except ValueError:
            continue

        return vault_notes.Note(root.name, within.as_posix())
    return None


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _sections(brief: str, roots: tuple[Path, ...]) -> list[_Section]:
    """Each section of a note under *roots* that the page draws in *brief*."""
    parts = status.split(invisible.removed(brief))
    found: list[_Section] = []
    text = functools.cache(_text)

    def linked(bullet: str) -> str | None:
        for path, heading in linked_asks.named(bullet, roots):
            section = linked_asks.section(text(path), heading)
            if section is None:
                continue

            if note := _note(path, roots):
                found.append(_Section(note, path, text(path), heading))
            return section
        return None

    waiting = record.asking_labels(reading.entries(brief))
    needs_bullets.items(now.parse(parts.now).needs, waiting, linked)
    return found


def drawn(brief: str, roots: tuple[Path, ...], plugins: Plugins) -> list[dict]:
    """Each section the page draws in *brief*, with the text of its blocks."""
    shown = functools.cache(lambda path, raw: document.body(plugins, path, raw) or raw)
    return [
        {
            "id": each.id,
            "blocks": brief_passages.blocks(
                linked_asks.section(shown(each.path, each.raw), each.heading) or ""
            ),
        }
        for each in _sections(brief, roots)
    ]


def asks(channel: str, brief: str, roots: tuple[Path, ...], plugins: Plugins) -> list[Ask]:
    """The sections drawn in *brief*, the text of *channel*'s, that are in notes it may read."""
    read = functools.cache(lambda note: vault_notes.read(channel, *note, roots, plugins))
    return [
        Ask(each.id, each.note, note, *span)
        for each in _sections(brief, roots)
        if "problem" not in (note := read(each.note))
        and (span := linked_asks.span(note["text"], each.heading))
    ]


def _threads(found: abc.Iterable[Ask]) -> abc.Iterator[tuple[str, Ask, dict, dict]]:
    """Each thread on a passage of the sections *found*: its id on the page, as two notes may have
    like threads, its section, the thread, and where the page shows it."""
    for ask in found:
        for thread in ask.read["threads"]:
            span = thread["span"]
            if not span or span[0] < ask.start or ask.end < span[1]:
                continue

            at = brief_passages.shown(ask.text, (span[0] - ask.start, span[1] - ask.start))
            if at:
                yield f"{ask.id}:{thread['id']}", ask, thread, at._asdict()


def threads(found: abc.Iterable[Ask]) -> list[dict]:
    """The threads on passages of the sections *found*, as the page shows them in the brief."""
    return [
        {**thread, "id": on_page, "span": None, "where": where}
        for on_page, _, thread, where in _threads(found)
    ]


def replied(found: abc.Iterable[Ask], thread: object) -> dict | None:
    """What says to vault_comments.add which thread of a note *thread*, one of `threads`, is."""
    return next(
        (
            {**ask.note._asdict(), "thread": each["id"]}
            for on_page, ask, each, _ in _threads(found)
            if on_page == thread
        ),
        None,
    )


def passages(found: abc.Iterable[Ask], asked: brief_passages.Shown) -> list[tuple[str, dict]]:
    """For each section that has *asked* once, its id, and what says to vault_comments.add where
    that is."""
    return [
        (
            ask.id,
            {
                **ask.note._asdict(),
                "read": ask.read["text"],
                "start": ask.start + span[0],
                "end": ask.start + span[1],
            },
        )
        for ask in found
        if not isinstance(span := brief_passages.span(ask.text, asked), str)
    ]
