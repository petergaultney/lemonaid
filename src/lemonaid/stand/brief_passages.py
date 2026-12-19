"""Where a passage the brief pane shows is in the brief file.

The pane draws the brief's sections in its own order, so the page can't say where in the file a
selection is. It says instead which block it is in, a paragraph, bullet, heading or cell, by the
block's text, and where in that text it starts and ends, with each run of whitespace counted as one
space. A block is found in the file by that text, and a passage in it only within its plain text:
never in code, a link's target, markup or a comment, and never in a block the brief has twice.
Each answer is checked by marking it in the file and reading the marks back where the page shows
them.
"""

import re
import typing as ty
from collections import abc

import markdown_it
from markdown_it import token as md_token

from ..brief import frontmatter

_PARSER = markdown_it.MarkdownIt("commonmark").enable(["table", "strikethrough"])  # as drawn
_MARKS = ("\ue000", "\ue001")  # private use: no Markdown means anything by them


class _Piece(ty.NamedTuple):
    shown: str
    at: int | None  # where *shown* starts in the file, when it is plain text found there


class _Block(ty.NamedTuple):
    pieces: tuple[_Piece, ...]

    @property
    def raw(self) -> str:
        return "".join(p.shown for p in self.pieces)


class Shown(ty.NamedTuple):
    block: str  # the block's text, whitespace collapsed
    start: int
    end: int


def _past(text: str, found: str, at: int, end: int) -> int:
    where = text.find(found, at, end) if found else -1
    return at if where < 0 else where + len(found)


def _pieces(
    children: abc.Iterable[md_token.Token], text: str, at: int, end: int
) -> abc.Iterator[_Piece]:
    href = ""
    for child in children:
        if child.type == "text":
            where = text.find(child.content, at, end) if child.content else -1
            yield _Piece(child.content, where if where >= 0 else None)
            at = _past(text, child.content, at, end)
        elif child.type in ("softbreak", "hardbreak"):
            yield _Piece("\n", None)
        elif child.type == "code_inline":
            yield _Piece(child.content, None)
            at = _past(text, child.content, at, end)
        elif child.type == "html_inline":
            at = _past(text, child.content, at, end)
        elif child.type == "link_open":
            href = str(child.attrs.get("href", ""))
        elif child.type == "link_close":
            at = _past(text, href, at, end)
        elif child.type == "image":
            at = _past(text, str(child.attrs.get("src", "")), at, end)


def _blocks(text: str) -> abc.Iterator[_Block]:
    """Each block of the brief's prose after its frontmatter, as the page shows its text."""
    lines = [0, *(m.end() for m in re.finditer("\n", text))]
    after = len(text) - len(frontmatter.split(text)[1])
    for token in _PARSER.parse(text):
        if token.type != "inline" or not token.map or lines[token.map[0]] < after:
            continue

        end = lines[token.map[1]] if token.map[1] < len(lines) else len(text)
        yield _Block(tuple(_pieces(token.children or (), text, lines[token.map[0]], end)))


def _collapsed(raw: str) -> tuple[str, list[int]]:
    """*raw* with each run of whitespace one space and none at either end, and where in *raw*
    each of its characters is."""
    words = list(re.finditer(r"\S+", raw))
    where = [
        i
        for n, word in enumerate(words)
        for i in ([word.start() - 1] if n else []) + list(range(word.start(), word.end()))
    ]
    return " ".join(w.group() for w in words), where


def _in_file(block: _Block, raw_at: int) -> int | None:
    """Where in the file the character at *raw_at* of *block*'s text is, if it is plain text."""
    passed = 0
    for piece in block.pieces:
        if raw_at < passed + len(piece.shown):
            return None if piece.at is None else piece.at + raw_at - passed
        passed += len(piece.shown)
    return None


def _marked(text: str, span: tuple[int, int]) -> str:
    start, end = span
    return text[:start] + _MARKS[0] + text[start:end] + _MARKS[1] + text[end:]


def shown(text: str, span: tuple[int, int]) -> Shown | None:
    """The passage *span* of the file *text* as the page shows it, if all of it is in one block's
    plain text."""
    if not 0 <= span[0] < span[1] <= len(text):
        return None

    for block in _blocks(_marked(text, span)):
        raw = block.raw
        if _MARKS[0] not in raw or _MARKS[1] not in raw:
            continue

        first, second = raw.index(_MARKS[0]), raw.index(_MARKS[1])
        starts, ends = _in_file(block, first), _in_file(block, second)
        if starts is None or ends is None:
            return None

        collapsed, where = _collapsed(raw.replace(_MARKS[0], "").replace(_MARKS[1], ""))
        starts = [i for i, at in enumerate(where) if at >= first]
        ends = [i + 1 for i, at in enumerate(where) if at < second - 1]
        if not starts or not ends or starts[0] >= ends[-1]:
            return None

        return Shown(collapsed, starts[0], ends[-1])
    return None


def span(text: str, asked: Shown) -> tuple[int, int] | str:
    """The span of the file *text* the page shows as *asked*, or why there is no one such span."""
    found = [b for b in _blocks(text) if _collapsed(b.raw)[0] == asked.block]
    if not found:
        return "that line isn't in the brief as it is now: select words of a paragraph or bullet"
    if len(found) > 1:
        return "the brief has that line more than once, so the stand can't tell which you mean"

    collapsed, where = _collapsed(found[0].raw)
    if not 0 <= asked.start < asked.end <= len(collapsed):
        return "select the passage to comment on"

    start, last = _in_file(found[0], where[asked.start]), _in_file(found[0], where[asked.end - 1])
    if start is None or last is None or shown(text, (start, last + 1)) != asked:
        return "start and end the selection on plain words, not on code or a link's address"

    return start, last + 1
