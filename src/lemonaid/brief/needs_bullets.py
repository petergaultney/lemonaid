"""What a brief's lemon needs from its user, one item per top-level Needs bullet.

A bullet's label is its text before a colon, or the whole bullet. A thread's bullet is
labelled with its number, and one that links to a heading in a document holds that section.
Bold or italic markers are ignored; code spans are kept as written.
"""

import dataclasses
import re
from collections import abc

from .. import quoted

_TOP_LEVEL_BULLET = re.compile(r"[-*+]\s+(?P<text>.*)")
_CODE_SPAN = re.compile(r"(`+)(?P<code>.+?)\1")
_EMPHASIS = re.compile(r"\*+|(?<!\w)_+|_+(?!\w)")  # intraword underscores are not emphasis
_MD_LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?:<[^>]*>|[^)]*)\)")
_SPACES = re.compile(r"\s+")
_LEAD = re.compile(r":(?:\s|$)")


@dataclasses.dataclass(frozen=True)
class Item:
    text: str  # Markdown: the bullet without its marker, its sub-bullets indented under it
    label: str = ""  # what an answer to it names, or "" for a bullet with nothing to answer
    entry: str = ""  # Markdown: the section it links to


def _segments(text: str) -> abc.Iterator[tuple[str, bool]]:
    """*text* in pieces, each with whether it is a code span (backticks included)."""
    end = 0
    for span in _CODE_SPAN.finditer(text):
        yield text[end : span.start()], False
        yield span[0], True
        end = span.end()

    yield text[end:], False


def _unmarked(text: str) -> str:
    """*text* without emphasis markers or repeated spaces, its code spans left as written."""
    return "".join(
        piece if code else _SPACES.sub(" ", _EMPHASIS.sub("", piece))
        for piece, code in _segments(text)
    ).strip()


def _plain(text: str) -> str:
    unlinked = _MD_LINK.sub(r"\g<text>", text)
    return " ".join(_CODE_SPAN.sub(r"\g<code>", _unmarked(unlinked)).split()).casefold()


def _lead(text: str) -> str:
    """*text* up to its first colon outside a code span that ends a word, or all of it."""
    done = 0
    for piece, code in _segments(text):
        if not code and (colon := _LEAD.search(piece)):
            return text[: done + colon.start()].strip()

        done += len(piece)

    return text


def _labels(label: str, bullet: str) -> bool:
    plain_label, plain_bullet = _plain(label), _plain(bullet.splitlines()[0])
    return bool(plain_label) and (
        plain_bullet == plain_label or plain_bullet.startswith(f"{plain_label}:")
    )


def _bullets(needs: str) -> abc.Iterator[str]:
    """Each top-level item of Needs with its continuation lines; a paragraph is one item."""
    lines: list[str] = []
    for line in needs.splitlines():
        if (bullet := _TOP_LEVEL_BULLET.fullmatch(line)) and lines:
            yield "\n".join(lines).strip()
            lines = []
        lines.append(bullet["text"] if bullet else line)

    if any(line.strip() for line in lines):
        yield "\n".join(lines).strip()


def _item(text: str, threads: abc.Collection[str], linked: abc.Callable[[str], str | None]) -> Item:
    if label := next((label for label in threads if _labels(label, text)), ""):
        return Item(text, label)

    section = linked(text)
    return (
        Item(text)
        if section is None
        else Item(text, _MD_LINK.sub(r"\g<text>", labels_of(text)), section)
    )


def items(
    needs: str,
    threads: abc.Collection[str],
    linked: abc.Callable[[str], str | None],
) -> tuple[Item, ...]:
    """Needs as items; () when no bullet is a thread's, by the labels *threads*, or links to a section."""
    found = tuple(_item(text, threads, linked) for text in _bullets(needs))
    return found if any(item.label for item in found) else ()


def labels_of(bullet: str) -> str:
    return _lead(_unmarked(bullet.splitlines()[0]))


def labels(needs: str, without: str = "") -> list[str]:
    """Each Needs bullet's label, leaving out the bullet labelled *without*."""
    return [
        labels_of(bullet)
        for bullet in _bullets(needs)
        if not (without and _labels(without, bullet))
    ]


def answer(label: str, text: str) -> str:
    return f"Answer to {label}:\n\n{quoted.block(text)}"
