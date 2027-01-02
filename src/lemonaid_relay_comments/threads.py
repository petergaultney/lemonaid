"""Relay Comment threads in a Markdown document.

A thread is an optional `{==highlight==}` followed by one or more comment blocks,
`{{key="value" ...>>text<<}}`, with nothing in between. The Relay Comments plugin reads
the attributes in any order and omits `authorId` when it equals `author`, so both are
optional here too; a block's author is `author`, falling back to `authorId`.
"""

import bisect
import hashlib
import re
from collections import abc

COMMENT_LIMIT = 4000
PASSAGE_LIMIT = 1500

_ATTRS = r'(?:\s*[A-Za-z_][\w-]*="[^"]*")*'
_BLOCK = re.compile(r"\{\{(" + _ATTRS + r")\s*>>(.*?)<<\}\}", re.S)
_THREAD = re.compile(r"(?:\{==.*?==\})?(?:\{\{" + _ATTRS + r"\s*>>.*?<<\}\})+", re.S)
_ATTR = re.compile(r'([A-Za-z_][\w-]*)="([^"]*)"')
_HIGHLIGHT = re.compile(r"\{==(.*?)==\}", re.S)
_SEPARATOR_ROW = re.compile(r"^\s*\|?(\s*:?-+:?\s*\|)+\s*:?-*:?\s*\|?\s*$")
_DASHES = re.compile(r"-{3,}")
_AROUND_PIPE = re.compile(r"[ \t]*\|[ \t]*")
_WHITESPACE = re.compile(r"\s+")
_HEADING = re.compile(r"#{1,6} +\S")
_FENCE = re.compile(r"\s{0,3}(`{3,}|~{3,})(.*)")


def _normalized(thread: str) -> str:
    """The thread with its layout removed, as lemonaid normalized it when it keyed threads."""
    lines = (
        _DASHES.sub("---", line) if _SEPARATOR_ROW.match(line) else line
        for line in thread.splitlines()
    )
    return _WHITESPACE.sub(" ", _AROUND_PIPE.sub("|", "\n".join(lines))).strip()


def shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text

    return (
        f"{text[:limit]}... ({len(text) - limit} characters omitted; read the source for the rest)"
    )


def last_block(thread: str) -> tuple[str, str]:
    """(author, text) of the thread's last block."""
    attrs_raw, text = _BLOCK.findall(thread)[-1]
    attrs = dict(_ATTR.findall(attrs_raw))
    return attrs.get("author") or attrs.get("authorId", ""), text


def blocks(thread: str) -> list[tuple[str, str]]:
    """(author, text) of each of the thread's blocks, in order."""
    found = []
    for attrs_raw, said in _BLOCK.findall(thread):
        attrs = dict(_ATTR.findall(attrs_raw))
        found.append((attrs.get("author") or attrs.get("authorId", ""), said))
    return found


def highlighted(thread: str, start: int) -> tuple[int, int] | None:
    """The span of the text the thread starting at `start` highlights, if it has a highlight."""
    found = _HIGHLIGHT.match(thread)
    return (start + found.start(1), start + found.end(1)) if found else None


def threads(text: str) -> list[str]:
    return [m.group(0) for m in _THREAD.finditer(text)]


def located(text: str) -> list[tuple[str, int]]:
    """Each thread with the offset in `text` where it starts."""
    return [(m.group(0), m.start()) for m in _THREAD.finditer(text)]


def key(thread: str) -> str:
    """Unchanged since the watcher kept Relay threads itself, so its saved cursors still match."""
    return hashlib.sha1(_normalized(thread).encode()).hexdigest()[:16]


def unanswered(text: str, mine: abc.Set[str]) -> list[str]:
    """Threads whose last block is not signed with one of `mine`."""
    return [t for t in threads(text) if last_block(t)[0] not in mine]


def gist(thread: str) -> str:
    author, text = last_block(thread)
    return f"{author}: {text.strip().replace(chr(10), ' ')[:100]}"


def _headings(lines: list[str]) -> list[str]:
    """For each line, the nearest Markdown heading above it that is outside a code fence."""
    out: list[str] = []
    heading, fence = "", ""
    for line in lines:
        out.append(heading)
        opened = _FENCE.match(line)
        if fence:
            fence = (
                "" if opened and opened[1].startswith(fence) and not opened[2].strip() else fence
            )
        elif opened:
            fence = opened[1]
        elif _HEADING.match(line):
            heading = line.strip()

    return out


def _nearest_prose(lines: list[str]) -> list[str]:
    """For each line, its text without comment blocks, or the nearest non-blank one above it."""
    out: list[str] = []
    for line in lines:
        cleaned = body_without_threads(line)
        out.append(cleaned if cleaned.strip() else (out[-1] if out else ""))

    return out


def _quoted(text: str) -> str:
    """Every line marked, so a blank line in the text cannot end the quote and leave the rest
    passing for the wake's own words."""
    return "\n".join(f"> {line}" if line else ">" for line in text.split("\n"))


def _passage(thread: str, where: list[str], prose: list[str], index: int) -> str:
    if highlight := _HIGHLIGHT.match(thread):
        label, shown = "Highlighted text", highlight.group(1)
    else:
        label = "Line the comment is attached to"
        shown = prose[index]
        if not shown:
            return ""

    return f"{label} ({', '.join(where)}):\n\n{_quoted(shorten(shown.strip(), PASSAGE_LIMIT))}\n\n"


def passages(text: str) -> list[tuple[str, str]]:
    """Each thread with what it is about, marked as the document's text ('' if nothing to show).

    A highlight is shown as is. Otherwise it is the line the thread sits on, or the nearest
    non-blank line above it, with comment blocks removed. Line breaks inside a comment or
    highlight do not end a line. The document is scanned once, however many threads it has.
    """
    masked = _THREAD.sub(lambda m: m.group(0).replace("\n", "\x00"), text)
    lines = [line.replace("\x00", "\n") for line in masked.split("\n")]
    line_starts = [0, *(m.end() for m in re.finditer("\n", masked))]
    newlines = [m.start() for m in re.finditer("\n", text)]
    headings = _headings(lines)
    prose = _nearest_prose(lines)

    def one(thread: str, start: int) -> str:
        where = [f"line {bisect.bisect_left(newlines, start) + 1}"]
        index = bisect.bisect_right(line_starts, start) - 1
        if heading := body_without_threads(headings[index]).lstrip("#").strip():
            where.append(f"under {heading}")

        return _passage(thread, where, prose, index)

    return [(thread, one(thread, start)) for thread, start in located(text)]


def full_text(thread: str, passage: str = "") -> str:
    """The passage, then the thread's last comment in full, quoted, under its author."""
    author, text = last_block(thread)
    return f"{passage}{author} wrote:\n\n{_quoted(shorten(text.strip(), COMMENT_LIMIT))}"


def body_without_threads(text: str) -> str:
    """The prose a human or lemon wrote: comment blocks removed, highlighted text kept."""

    def keep_highlight(m: re.Match[str]) -> str:
        h = _HIGHLIGHT.match(m.group(0))
        return h.group(1) if h else ""

    return _THREAD.sub(keep_highlight, text)
