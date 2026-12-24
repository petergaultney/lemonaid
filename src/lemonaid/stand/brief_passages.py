"""Where a passage the brief pane shows is in the brief file.

The pane draws the brief's sections in its own order, so the page can't say where in the file a
selection is. It says instead which block it is in, a paragraph, bullet, heading, cell or code
block, by the block's text, and where in that text it starts and ends, with each run of whitespace
counted as one space. A block is found in the file by that text, and a passage in it only within the
text shown: never in a link's target, markup or a comment, and never in a block the brief has twice.
An answer in prose is checked by marking it in the file and reading the marks back where the page
shows them. A code block's lines are in the file as shown, so there it needs no marks, which could
stop a fence being one.
"""

import re
import typing as ty
from collections import abc

import markdown_it
from markdown_it import token as md_token

from ..brief import frontmatter

_PARSER = markdown_it.MarkdownIt("commonmark").enable(["table", "strikethrough"])  # as drawn
_NOTE = 'if it comes from a linked note, open that note with "read here" and comment there'
MISSING = f"that passage isn't in the brief as it is now: select it again, or {_NOTE}"
REPEATED = f"the brief shows that passage's text more than once, so the stand can't tell which you mean: {_NOTE}"
_TASK = re.compile(r"\[[ xX]\]\s")  # a bullet's checkbox, which the page draws as no text
_UNSHOWN = re.compile(r"(?:\s|<wbr>|<!--.*?-->)*", re.DOTALL)  # such as a plugin's markers
_MARKS = ("\ue000", "\ue001")  # private use: no Markdown means anything by them


class _Piece(ty.NamedTuple):
    shown: str
    at: int | None  # where *shown* starts in the file, when it is found there as shown


class _Block(ty.NamedTuple):
    pieces: tuple[_Piece, ...]
    code: tuple[int, int] | None = None  # a code block's span in the file, with its fences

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
            opened = _past(text, child.markup, at, end)
            where = text.find(child.content, opened, end)
            yield _Piece(child.content, where if where >= 0 else None)
            at = _past(text, child.markup, _past(text, child.content, opened, end), end)
        elif child.type == "html_inline":
            at = _past(text, child.content, at, end)
        elif child.type == "link_open":
            href = str(child.attrs.get("href", ""))
        elif child.type == "link_close":
            at = _past(text, href, at, end)
        elif child.type == "image":
            at = _past(text, str(child.attrs.get("src", "")), at, end)


def _untasked(pieces: tuple[_Piece, ...]) -> tuple[_Piece, ...]:
    """A bullet's *pieces* without the checkbox it starts with, if it has one."""
    box = _TASK.match(pieces[0].shown) if pieces else None
    if box is None:
        return pieces

    first = pieces[0]
    return (
        _Piece(first.shown[box.end() :], None if first.at is None else first.at + box.end()),
        *pieces[1:],
    )


def _code(token: md_token.Token, text: str, start: int, end: int) -> _Block:
    """The code block *token*, from *start* to *end* of the file, a piece for each line."""
    in_file = list(re.finditer(r"[^\n]*\n?", text[start:end]))[token.type == "fence" :]
    pieces = []
    for shown_line, line in zip(token.content.splitlines(keepends=True), in_file, strict=False):
        # what a list or quote around the block puts before each line isn't shown
        prefix = len(line.group()) - len(shown_line)
        found = prefix >= 0 and line.group().endswith(shown_line)
        pieces.append(_Piece(shown_line, start + line.start() + prefix if found else None))
    return _Block(tuple(pieces), (start, end))


def _blocks(text: str) -> abc.Iterator[_Block]:
    """Each block of the brief after its frontmatter, as the page shows its text."""
    lines = [0, *(m.end() for m in re.finditer("\n", text))]
    after = len(text) - len(frontmatter.split(text)[1])
    tokens = _PARSER.parse(text)
    for i, token in enumerate(tokens):
        if not token.map or lines[token.map[0]] < after:
            continue

        start = lines[token.map[0]]
        end = lines[token.map[1]] if token.map[1] < len(lines) else len(text)
        if token.type == "inline":
            pieces = tuple(_pieces(token.children or (), text, start, end))
            in_bullet = i > 1 and tokens[i - 2].type == "list_item_open"
            yield _Block(_untasked(pieces) if in_bullet else pieces)
        elif token.type in ("fence", "code_block"):
            yield _code(token, text, start, end)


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


def blocks(text: str) -> list[str]:
    """The text of each block of *text*, as a passage names it (`Shown.block`)."""
    return [_collapsed(each.raw)[0] for each in _blocks(text)]


def _in_file(block: _Block, raw_at: int) -> int | None:
    """Where in the file the character at *raw_at* of *block*'s text is, if it is found there."""
    passed = 0
    for piece in block.pieces:
        if raw_at < passed + len(piece.shown):
            return None if piece.at is None else piece.at + raw_at - passed
        passed += len(piece.shown)
    return None


def _marked(text: str, span: tuple[int, int]) -> str:
    start, end = span
    return text[:start] + _MARKS[0] + text[start:end] + _MARKS[1] + text[end:]


def _in_code(text: str, span: tuple[int, int]) -> Shown | None:
    """The passage *span*, if it is in one code block, or takes in the block and around it only
    its fences and what the page doesn't show."""
    start, end = span
    for block in _blocks(text):
        if block.code is None or end <= block.code[0] or block.code[1] <= start:
            continue

        around = text[start : block.code[0]], text[block.code[1] : end]
        if not all(_UNSHOWN.fullmatch(each) for each in around):
            return None

        collapsed, where = _collapsed(block.raw)
        in_file = [
            None if piece.at is None else piece.at + i
            for piece in block.pieces
            for i in range(len(piece.shown))
        ]
        within = [
            i
            for i, at in enumerate(in_file[w] for w in where)
            if at is not None and start <= at < end
        ]
        return Shown(collapsed, within[0], within[-1] + 1) if within else None
    return None


def shown(text: str, span: tuple[int, int]) -> Shown | None:
    """The passage *span* of the file *text* as the page shows it, if all of it is in one block's
    text."""
    if not 0 <= span[0] < span[1] <= len(text):
        return None
    if found := _in_code(text, span):
        return found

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
        return MISSING
    if len(found) > 1:
        return REPEATED

    collapsed, where = _collapsed(found[0].raw)
    if not 0 <= asked.start < asked.end <= len(collapsed):
        return "select the passage to comment on"

    start, last = _in_file(found[0], where[asked.start]), _in_file(found[0], where[asked.end - 1])
    if start is None or last is None or shown(text, (start, last + 1)) != asked:
        return "that passage can't be placed in the brief: select a little more or less of it"

    return start, last + 1
