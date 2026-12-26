"""What a plugin's `threads` operation prints, read into records.

Each line is a field name, a space, and its value. `thread <key>` starts a record that
the lines after it describe, and within it `comment <author>` starts one of its comments, which
`at`, `lemon` and `body` lines after it describe; `note` and `incomplete` describe the whole
reading. Unknown fields are skipped, so a plugin may print fields a later lemonaid will read.
"""

import dataclasses
from collections import abc

_GIST_LIMIT = 100


@dataclasses.dataclass(frozen=True)
class Said:
    """One comment in a thread, for a reader that shows the whole thread."""

    author: str
    at: str  # ISO 8601, or "" when the plugin doesn't know
    lemon: bool  # a lemon wrote it
    body: str


@dataclasses.dataclass(frozen=True)
class Thread:
    key: str
    last: str  # who wrote last; "" when the plugin doesn't know
    waiting: bool  # it waits on the reader named in the call
    text: str
    gist: str
    span: tuple[int, int] | None = None  # the passage it marks, in code points of the text read
    comments: tuple[Said, ...] = ()  # every comment, in order; () when the plugin doesn't say
    resolved: bool = False
    resolvable: bool = False  # the plugin resolves it when asked


@dataclasses.dataclass(frozen=True)
class Reading:
    threads: tuple[Thread, ...]
    notes: tuple[str, ...]  # shown ahead of this plugin's new threads, e.g. how to answer them
    complete: bool  # False: some threads may be missing, so none is taken as answered


def _span(values: list[str]) -> tuple[int, int] | None:
    parts = values[0].split() if values else []
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None

    start, end = int(parts[0]), int(parts[1])
    return (start, end) if start <= end else None


def _said(fields: abc.Mapping[str, list[str]]) -> Said:
    return Said(
        fields["comment"][0],
        (fields.get("at") or [""])[0],
        "lemon" in fields,
        "\n".join(fields.get("body", [])),
    )


def _thread(fields: abc.Mapping[str, list[str]], key: str, said: list[Said]) -> Thread:
    text = "\n".join(fields.get("text", []))
    gist = (fields.get("gist") or [" ".join(text.split())[:_GIST_LIMIT]])[0]
    return Thread(
        key,
        (fields.get("last") or [""])[0],
        "waiting" in fields,
        text,
        gist,
        _span(fields.get("span", [])),
        tuple(said),
        "resolved" in fields,
        "resolvable" in fields,
    )


_THREAD_FIELDS = ("last", "waiting", "gist", "text", "span", "resolved", "resolvable")
_COMMENT_FIELDS = ("at", "lemon", "body")


def parse(output: str) -> Reading:
    threads: list[Thread] = []
    notes: list[str] = []
    complete = True
    current: tuple[str, dict[str, list[str]], list[Said]] | None = None
    comment: dict[str, list[str]] | None = None  # the comment being read, in *current*

    def close_comment() -> None:
        nonlocal comment
        if current and comment:
            current[2].append(_said(comment))
        comment = None

    for line in output.split("\n"):
        name, _, value = line.partition(" ")
        if name == "thread" and value:
            close_comment()
            if current:
                threads.append(_thread(current[1], current[0], current[2]))
            current = value, {}, []
        elif name == "note":
            notes.append(value)
        elif name == "incomplete":
            complete = False
        elif current and name == "comment":
            close_comment()
            comment = {"comment": [value]}
        elif comment is not None and name in _COMMENT_FIELDS:
            comment.setdefault(name, []).append(value)
        elif current and name in _THREAD_FIELDS:
            current[1].setdefault(name, []).append(value)
    close_comment()
    if current:
        threads.append(_thread(current[1], current[0], current[2]))
    return Reading(tuple(threads), tuple(notes), complete)


FAILED = Reading((), (), False)
