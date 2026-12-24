"""Comments over HTTP: the script each page's HTML gets, and what it reads and sends.

A page polls with the `stamp` it last saw and is answered with the threads only once they
changed. What it sends is untrusted: anyone with the page's link can send it.
"""

import functools
import html
import json
import typing as ty
import urllib.parse
from collections import abc

from .. import store, wake
from . import log, readers, threads, told

PATH = f"{store.RESERVED}/comments"
SCRIPT = f"{store.RESERVED}/comments.js"
ANCHORS = f"{store.RESERVED}/penciled.js"
KEYS = f"{store.RESERVED}/pass_prefix.js"
COMMENTED = frozenset({".html", ".htm"})

_MAX_SENT = 128 * 1024
_MAX_QUOTE = 8000
_MAX_CONTEXT = 200
_MAX_KEY = 64
_CONTROLS = dict.fromkeys(set(range(0x20)) - {0x09, 0x0A} | set(range(0x7F, 0xA0)))


class Result(ty.NamedTuple):
    status: int
    content: str | dict[str, ty.Any]


def tag(page: store.Page, file: str, reader: readers.Reader) -> bytes:
    """The script element that puts comments on *file* of *page* for *reader*."""
    attributes = {
        "data-lemonaid-comments": file,
        "data-name": reader.name,
        "data-standing": reader.standing,
        "data-pass": readers.pass_for(page, reader),
        "data-version": str(page.changed),
    }
    written = " ".join(f'{name}="{html.escape(value)}"' for name, value in attributes.items())
    up = "../" * file.count("/")
    return f'\n<script type="module" src="{up}{SCRIPT}" {written}></script>\n'.encode()


def _shown(page: store.Page) -> dict[str, ty.Any]:
    stamp = log.stamp(page)  # before the read, so a change during it is fetched again
    records = log.read(page)
    found = [
        {**each._asdict(), "waiting": each.waiting, "comments": [_public(c) for c in each.comments]}
        for each in threads.of(records)
    ]
    return {
        "stamp": stamp,
        "threads": found,
        "answer": log.last_answer(records),
        "version": str(page.changed),
    }


def _public(record: log.Record) -> log.Record:
    return {name: value for name, value in record.items() if name not in ("key", "anchor", "file")}


def get(page: store.Page, query: str) -> Result:
    seen = urllib.parse.parse_qs(query).get("stamp", [""])[0]
    return Result(
        200,
        {"stamp": seen, "version": str(page.changed)} if seen == log.stamp(page) else _shown(page),
    )


def _writable(text: str) -> str:
    """*text* without what can't be written as UTF-8, or would act on a terminal that shows it."""
    return text.translate(_CONTROLS).encode("utf-8", "replace").decode()


def _anchor(sent: object) -> tuple[dict[str, ty.Any] | None, str]:
    """The text *sent* says a comment is about, with nothing else it may hold; or why not."""
    if sent is None:
        return None, ""

    if not isinstance(sent, dict):
        return None, "an anchor must be an object"

    texts = {name: sent.get(name) for name in ("quote", "prefix", "suffix")}
    places = {name: sent.get(name) for name in ("start", "end")}
    if not all(isinstance(t, str) for t in texts.values()) or not texts["quote"]:
        return None, "an anchor needs its quote, prefix and suffix"

    if not all(type(p) is int for p in places.values()):
        return None, "an anchor needs its start and end"

    if len(texts["quote"]) > _MAX_QUOTE:
        return None, f"select at most {_MAX_QUOTE} characters"

    if max(len(texts["prefix"]), len(texts["suffix"])) > _MAX_CONTEXT:
        return None, "an anchor's prefix and suffix are too long"

    return {name: _writable(text) for name, text in texts.items()} | places, ""


def _file_problem(page: store.Page, file: object) -> str:
    if not isinstance(file, str) or "\0" in file:
        return "a comment needs its file"

    path = (page.path / file).resolve()
    within = path.is_relative_to(page.path.resolve()) and path.is_file()
    return "" if within and path.suffix.lower() in COMMENTED else "no such file on this page"


def _add(page: store.Page, asked: dict[str, ty.Any], reader: readers.Reader) -> tuple[str, str]:
    """Add the comment *asked* holds; returns its id if it is new, and why not."""
    body, key, thread = (asked.get(name, "") for name in ("body", "key", "thread"))
    if not all(isinstance(each, str) for each in (body, key, thread)) or len(key) > _MAX_KEY:
        return "", "body, key and thread must be texts"

    about: dict[str, object] = {}
    if not thread:
        anchor, problem = _anchor(asked.get("anchor"))
        problem = problem or _file_problem(page, asked.get("file"))
        if problem:
            return "", problem

        about = {"file": asked["file"], **({"anchor": anchor} if anchor else {})}
    record, new, problem = log.add(
        page, reader.name, _writable(body), thread, key, reader=reader.standing, **about
    )
    return (record["id"] if record and new else ""), problem


def post(
    page: store.Page,
    sent: bytes,
    known: abc.Callable[[str], bool],
    commented: abc.Callable[[str, str, str], None],
) -> Result:
    """Do what a page sent: `do` is `comment`, `resolve` or `reopen`. Answers as `get` does."""
    if len(sent) > _MAX_SENT:
        return Result(413, "too large")

    try:
        asked = json.loads(sent)
    except ValueError:
        asked = None
    if not isinstance(asked, dict):
        return Result(400, "a comment must be a JSON object")

    reader = readers.by_pass(page, asked.get("pass"), asked.get("name"), known)
    if reader is None:
        return Result(403, "this page no longer knows who you are; reload it")

    act, thread = asked.get("do"), asked.get("thread", "")
    new = ""
    if act == "comment":
        new, problem = _add(page, asked, reader)
    elif act == "resolve" and isinstance(thread, str):
        problem = log.resolve(page, thread, reader.name, reader=reader.standing)
    elif act == "reopen" and isinstance(thread, str):
        problem = log.reopen(page, thread)
    else:
        problem = "`do` must be comment, resolve or reopen"
    if problem:
        return Result(400, problem)

    if new:
        commented(page.owner, page.name, new)
    return Result(200, _shown(page))


def _tell(chosen: abc.Mapping[str, str], owner: str, name: str, new: list[str]) -> None:
    page = next((p for p in store.of(owner) if p.name == name), None)
    if page and (body := told.message(name, log.read(page), new, chosen)):
        wake.tell(owner, name, body)


def teller(chosen: abc.Mapping[str, str]) -> abc.Callable[[str, str, str], None]:
    """A function that tells page (owner, name)'s lemon of a new comment, by its id; *chosen* is
    the user's own instructions (`told.instructions`)."""
    return wake.waker(functools.partial(_tell, chosen))
