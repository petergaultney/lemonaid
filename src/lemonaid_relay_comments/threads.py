"""Relay Comment threads in a Markdown document.

A thread is an optional `{==highlight==}` followed by one or more comment blocks,
`{{key="value" ...>>text<<}}`, with nothing in between. The Relay Comments plugin reads
the attributes in any order and omits `authorId` when it equals `author`, so both are
optional here too; a block's author is `author`, falling back to `authorId`.

Blocks inside Markdown code (fences and inline spans) are examples, not comments.
"""

import hashlib
import re
from collections import abc

COMMENT_LIMIT = 4000

_ATTRS = r'(?:\s*[A-Za-z_][\w-]*="[^"]*")*'
_BLOCK = re.compile(r"\{\{(" + _ATTRS + r")\s*>>(.*?)<<\}\}", re.S)
_THREAD = re.compile(r"(?:\{==.*?==\})?(?:\{\{" + _ATTRS + r"\s*>>.*?<<\}\})+", re.S)
_ATTR = re.compile(r'([A-Za-z_][\w-]*)="([^"]*)"')
_HIGHLIGHT = re.compile(r"\{==(.*?)==\}", re.S)
_SEPARATOR_ROW = re.compile(r"^\s*\|?(\s*:?-+:?\s*\|)+\s*:?-*:?\s*\|?\s*$")
_DASHES = re.compile(r"-{3,}")
_AROUND_PIPE = re.compile(r"[ \t]*\|[ \t]*")
_WHITESPACE = re.compile(r"\s+")
_FENCE_OPEN = re.compile(r"[ \t]*(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(`+)[^`\n]+?\1")


def _normalized(thread: str) -> str:
    """The thread with its layout removed, as lemonaid normalized it when it keyed threads."""
    lines = (
        _DASHES.sub("---", line) if _SEPARATOR_ROW.match(line) else line
        for line in thread.splitlines()
    )
    return _WHITESPACE.sub(" ", _AROUND_PIPE.sub("|", "\n".join(lines))).strip()


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text

    return (
        f"{text[:limit]}... ({len(text) - limit} characters omitted; read the source for the rest)"
    )


def attributes(thread: str) -> list[dict[str, str]]:
    return [dict(_ATTR.findall(attrs_raw)) for attrs_raw, _ in _BLOCK.findall(thread)]


def blocks(thread: str) -> list[tuple[str, str, str]]:
    """(author, authorId, text) of each block; either name stands in for the other when only
    one is given."""
    return [
        (a.get("author") or a.get("authorId", ""), a.get("authorId") or a.get("author", ""), text)
        for a, (_, text) in zip(attributes(thread), _BLOCK.findall(thread), strict=True)
    ]


def last_block(thread: str) -> tuple[str, str]:
    """(author, text) of the thread's last block."""
    author, _, text = blocks(thread)[-1]
    return author, text


def is_mine(thread: str, mine: abc.Set[str]) -> bool:
    """Whether the last block is signed with, or carries the id of, one of *mine*."""
    author, author_id, _ = blocks(thread)[-1]
    return author in mine or author_id in mine


def _fences(text: str) -> abc.Iterator[tuple[int, int]]:
    """A fence closes on a line of at least as many of its own marks; an unclosed one runs
    to the end, as in CommonMark."""
    opener, start, at = "", 0, 0
    for line in text.splitlines(keepends=True):
        if not opener and (found := _FENCE_OPEN.match(line)):
            opener, start = found[1], at
        elif opener and re.fullmatch(rf"{re.escape(opener[0])}{{{len(opener)},}}", line.strip()):
            yield start, at + len(line)
            opener = ""
        at += len(line)
    if opener:
        yield start, len(text)


def _code(text: str) -> list[tuple[int, int]]:
    """Code spans, found with every comment block blanked, so code inside a comment's text
    can't open a fence or span that hides the comments after it."""
    blanked = _BLOCK.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    fences = list(_fences(blanked))
    inline = [
        m.span()
        for m in _INLINE_CODE.finditer(blanked)
        if not any(start <= m.start() < end for start, end in fences)
    ]
    return fences + inline


def matches(text: str) -> list[re.Match[str]]:
    """The threads in *text*, leaving out examples inside code."""
    code = _code(text)
    return [m for m in _THREAD.finditer(text) if not any(s <= m.start() < e for s, e in code)]


def in_code(text: str, position: int) -> bool:
    return any(start <= position < end for start, end in _code(text))


def threads(text: str) -> list[str]:
    return [m.group(0) for m in matches(text)]


def key(thread: str) -> str:
    """Unchanged since the watcher kept Relay threads itself, so its saved cursors still match."""
    return hashlib.sha1(_normalized(thread).encode()).hexdigest()[:16]


def unanswered(text: str, mine: abc.Set[str]) -> list[str]:
    """Threads whose last block is not signed with, and does not carry the id of, one of `mine`."""
    return [t for t in threads(text) if not is_mine(t, mine)]


def gist(thread: str) -> str:
    author, text = last_block(thread)
    return f"{author}: {text.strip().replace(chr(10), ' ')[:100]}"


def full_text(thread: str) -> str:
    """The thread's last comment in full, line breaks kept, under its author."""
    author, text = last_block(thread)
    return f"{author}:\n{_shorten(text.strip(), COMMENT_LIMIT)}"


def body_without_threads(text: str) -> str:
    """The prose a human or lemon wrote: comment blocks removed, highlighted text kept."""

    out, at = [], 0
    for m in matches(text):
        h = _HIGHLIGHT.match(m.group(0))
        out += [text[at : m.start()], h.group(1) if h else ""]
        at = m.end()
    return "".join([*out, text[at:]])
