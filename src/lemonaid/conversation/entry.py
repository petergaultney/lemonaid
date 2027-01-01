"""One line of a lemon's conversation, the same whichever harness recorded it."""

import json
import typing as ty
from collections import abc
from pathlib import Path

USER = "user"  # typed by the lemon's user
LEMON = "lemon"
TOOL = "tool"  # a tool the lemon ran, folded to one line
OTHER = "other"  # input that is not the user's: mail, events, other sessions
COMPACTED = "compacted"  # the summary a harness writes in place of the conversation it compacted
FAILED = "failed"  # a turn that ended in an error, with why

_TAIL = 2 * 1024 * 1024
_MAX_TAIL = 64 * 1024 * 1024  # a transcript's records can each be megabytes of pasted images


class Entry(ty.NamedTuple):
    role: str
    text: str
    at: str  # ISO 8601 as the harness wrote it, or ""
    sender: str = ""  # who sent OTHER input, when the harness says
    files: tuple[tuple[str, int], ...] = ()  # (name, bytes) of each file sent with it
    send: str = ""  # the key its sender gave the send, when the harness records one
    given: tuple[str, ...] = ()  # paths of the files the lemon sent its user with this message
    call: str = ""  # the id of the lemon's call that sent them


def tail_records(path: Path, size: int = _TAIL) -> abc.Iterator[dict]:
    """The JSON records in the last *size* bytes of a JSONL file, oldest first."""
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            start = max(0, f.tell() - size)
            f.seek(start)
            lines = f.read().splitlines()
    except OSError:
        return

    for line in lines[1 if start else 0 :]:  # a tail's first line may be cut mid-record
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            yield record


def read_tail(
    path: Path,
    entries_of: abc.Callable[[abc.Iterable[dict]], abc.Iterable[Entry]],
    limit: int,
) -> list[Entry]:
    """The newest *limit* messages of a JSONL conversation. Records vary from a few bytes to
    megabytes, so the tail read grows until it holds *limit* messages, the whole file or
    `_MAX_TAIL`. A file that can't be opened has none."""
    try:
        total = path.stat().st_size
    except OSError:
        return []

    size = _TAIL
    while True:
        found = list(entries_of(tail_records(path, size)))
        if sum(each.role != TOOL for each in found) >= limit or size >= min(total, _MAX_TAIL):
            return newest(found, limit)

        size = min(size * 4, _MAX_TAIL)


def newest(entries: abc.Iterable[Entry], limit: int) -> list[Entry]:
    """The entries back to the *limit*th newest that isn't a tool call. A page folds each run of
    tool calls to one line, so they don't count toward *limit*."""
    found = list(entries)
    said = [at for at, each in enumerate(found) if each.role != TOOL]
    return found[said[-limit] :] if limit > 0 and len(said) >= limit else found


def one_line(text: str, width: int = 160) -> str:
    first = " ".join(text.split())
    return first if len(first) <= width else first[: width - 3] + "..."
