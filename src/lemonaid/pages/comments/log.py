"""A page's comments on disk: `<name>.comments.jsonl` beside the page, one JSON record a line.

The records are marj's (github.com/calebgregory/marj): a comment has `id`, `author`, `at` and
`body`, a reply names the comment it answers in `re`, and a resolution names the thread it
`resolves`. A thread's first comment also has `file`, which of the page's files it is on, and
`anchor`, Penciled's description of the text. `reader` says how a person's name is known
(`readers`), and `key` is what a browser sends again when it retries.
"""

import datetime as dt
import functools
import json
import os
import random
import secrets
import typing as ty
from collections import abc
from pathlib import Path

from ...log import get_logger
from .. import store

_log = get_logger("pages.comments")

Record = dict[str, ty.Any]

MAX_BODY = 8000
MAX_BYTES = 1024 * 1024
_ID_LETTERS = "bcdfghjkmnpqrstvwxz23456789"  # no vowels, so an id is never a word


def path_of(page: store.Page) -> Path:
    return page.path.parent / f"{page.name}.comments.jsonl"


def _record(line: str, where: Path) -> Record | None:
    try:
        found = json.loads(line)
    except ValueError:
        found = None
    if isinstance(found, dict):
        return found

    _log.warning("%s has a line that isn't a record", where)
    return None


def read(page: store.Page) -> list[Record]:
    path = path_of(page)
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return []

    return [found for line in lines if line and (found := _record(line, path))]


def stamp(page: store.Page) -> str:
    """A value that changes whenever the page's comments do."""
    try:
        found = path_of(page).stat()
    except FileNotFoundError:
        return "none"

    return f"{found.st_ino}-{found.st_mtime_ns}-{found.st_size}"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds")


def _new_id(taken: abc.Set[str]) -> str:
    pick = random.SystemRandom()
    length = 3
    while True:
        for _ in range(50):
            found = "".join(pick.choices(_ID_LETTERS, k=length))
            if found not in taken:
                return found

        length += 1


def _ends_its_line(path: Path) -> bool:
    """Whether *path*, which isn't empty, was left whole by whoever wrote to it last."""
    with open(path, "rb") as f:
        f.seek(-1, os.SEEK_END)
        return f.read(1) == b"\n"


def _append(page: store.Page, record: Record) -> str:
    line = json.dumps(record) + "\n"  # ASCII, so no character in a comment can end the line
    if not page.path.is_dir():
        return "this page was removed"

    path = path_of(page)
    size = path.stat().st_size if path.exists() else 0
    if size and not _ends_its_line(path):
        line = "\n" + line
    if size + len(line) > MAX_BYTES:
        return f"a page may keep at most {MAX_BYTES} bytes of comments"

    with open(path, "a") as f:
        f.write(line)
    return ""


def roots(records: abc.Iterable[Record]) -> dict[str, str]:
    """The thread each comment is in, by its id. An answer comes after what it answers."""
    found: dict[str, str] = {}
    for record in records:
        if "id" in record:
            answered = record.get("re")
            if not answered or answered in found:
                found[record["id"]] = found[answered] if answered else record["id"]
    return found


def last_answer(records: abc.Sequence[Record]) -> str:
    """The id of the lemon's last comment, or ""."""
    return next((r["id"] for r in reversed(records) if r.get("by") == "lemon" and "id" in r), "")


@functools.lru_cache(maxsize=512)
def _last_answer_on(page: store.Page, stamp: str) -> str:  # *stamp* only says when to read again
    return last_answer(read(page))


def latest(page: store.Page) -> str:
    """What there is to see on *page*: its version and, after a lemon's answer, that answer's id."""
    answer = _last_answer_on(page, stamp(page))
    return f"{page.changed}:{answer}" if answer else str(page.changed)


def _body_problem(body: str) -> str:
    if not body.strip():
        return "a comment needs some text"

    return f"a comment may be at most {MAX_BODY} characters" if len(body) > MAX_BODY else ""


def add(
    page: store.Page,
    author: str,
    body: str,
    thread: str = "",
    key: str = "",
    **more: object,
) -> tuple[Record | None, bool, str]:
    """Add a comment, which starts a thread, or with *thread* answers its last comment; *more*
    goes into the record. Returns the record, whether this call added it (False when *key*
    already had), and why not."""
    if problem := _body_problem(body):
        return None, False, problem

    with store.locked(page.owner, page.name):
        records = read(page)
        if earlier := next((r for r in records if key and r.get("key") == key), None):
            return earlier, False, ""

        within = roots(records)
        root = within.get(thread, "")
        if thread and not root:
            return None, False, f"No thread {thread!r} on this page"

        last = next((c for c in reversed(within) if within[c] == root), "") if root else ""
        record = {
            "id": _new_id({r["id"] for r in records if "id" in r}),
            "author": author,
            "at": _now(),
            "body": body,
            **({"re": last} if last else {}),
            **({"key": key} if key else {}),
            **more,
        }
        problem = _append(page, record)
    return (None, False, problem) if problem else (record, True, "")


def resolve(page: store.Page, thread: str, author: str, **more: object) -> str:
    """Resolve *thread*; returns why not, or "". Resolving a resolved thread changes nothing."""
    with store.locked(page.owner, page.name):
        records = read(page)
        root = roots(records).get(thread, "")
        if not root:
            return f"No thread {thread!r} on this page"

        if any(r.get("resolves") == root for r in records):
            return ""

        return _append(page, {"resolves": root, "author": author, "at": _now(), **more})


def reopen(page: store.Page, thread: str) -> str:
    """Reopen *thread* by removing its resolution; returns why not, or ""."""
    path = path_of(page)
    with store.locked(page.owner, page.name):
        root = roots(read(page)).get(thread, "")
        if not root:
            return f"No thread {thread!r} on this page"

        lines = path.read_text().splitlines(keepends=True)
        kept = [x for x in lines if (_record(x, path) or {}).get("resolves") != root]
        if len(kept) < len(lines):
            staged = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
            staged.write_text("".join(kept))
            staged.replace(path)
    return ""
