"""The last each connected grove said of itself, kept on disk so every view here shows the same
one, at once, and still has it when the connection is lost."""

import functools
import json
import os
import shutil
import time
import urllib.parse
from collections import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import grove_name, palette
from ..grove import from_json
from ..grove.tui.frame import Grove
from ..log import get_logger
from . import connections
from .connections import Connection

_log = get_logger("remote_groves")
STALE_SECONDS = 60.0  # with no word from the follower for this long, the grove counts as offline


def _own(data: abc.Mapping[str, Any]) -> abc.Mapping[str, Any]:
    """The name and color a grove's data gives it, which nothing checks before."""
    named = data.get("named")
    return named if isinstance(named, abc.Mapping) else {}


def called(connection: Connection, data: abc.Mapping[str, Any]) -> str:
    """What to call the grove that says *data* of itself: the name given here, else its own, else its
    machine's, and its address only for a stand too old to say."""
    given = (connection.name, _own(data).get("name"), data.get("host"))
    names = (grove_name.cleaned(each) for each in given if isinstance(each, str))
    return next(filter(None, names), "") or str(urllib.parse.urlsplit(connection.url).hostname)


@dataclass(frozen=True)
class Remote:
    connection: Connection
    grove: Grove
    # What *grove* was made from, which the window's page draws
    data: abc.Mapping[str, Any] = field(compare=False)
    heard: float = field(compare=False)  # when its stand last answered, epoch seconds
    problem: str  # why it is offline, or ""

    @property
    def name(self) -> str:
        return called(self.connection, self.data)

    @property
    def color(self) -> str:
        given = str(_own(self.data).get("color", ""))
        return given if palette.is_color(given) else grove_name.hued(self.connection.addresses[0])


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    with os.fdopen(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
        out.write(text)
    partial.replace(path)


def _contact(connection: Connection) -> dict[str, Any]:
    try:
        return json.loads((connection.folder / "contact.json").read_text())
    except (OSError, ValueError):
        return {}


def _record(connection: Connection, asked: float, problem: str, grove: str = "") -> None:
    """Save what a stand asked at *asked* said, unless the connection has gone or changed since, or
    a later answer is saved. One process at a time writes, so what is said of a grove is always of
    the copy beside it."""
    with connections.held(connection) as connected:
        was = _contact(connection)
        if not connected or asked < was.get("asked", 0.0) <= time.time():
            return

        path = connection.folder / "grove.json"
        if grove and not (path.exists() and path.read_text() == grove):
            _write(path, grove)
        heard = was.get("heard", 0.0) if problem else asked
        contact = {"asked": asked, "heard": heard, "problem": problem}
        _write(connection.folder / "contact.json", json.dumps(contact))


@functools.lru_cache(maxsize=16)
def _parsed(path: Path, _changed: int) -> tuple[Grove, dict[str, Any]] | None:
    try:
        data = json.loads(path.read_text())
        return from_json.grove(data), data
    except (OSError, ValueError) as error:
        _log.warning("can't read the saved grove %s: %s", path, error)
        return None


def _last(connection: Connection) -> Grove | None:
    path = connection.folder / "grove.json"
    try:
        parsed = _parsed(path, path.stat().st_mtime_ns)
    except OSError:
        return None

    return parsed[0] if parsed else None


def _tree_ids(grove: Grove | None) -> list[str]:
    return [tree.uid for block in (grove.blocks if grove else ()) for tree in block.trees]


def keep(connection: Connection, data: abc.Mapping[str, Any], asked: float) -> None:
    """Save *data*, having checked that this lemonaid can draw it (ValueError)."""
    now = _tree_ids(from_json.grove(data))
    if now and not any(now) and any(_tree_ids(_last(connection))):
        # its stand couldn't read its own IDs: taken as it is, each followed tree would look gone
        raise ValueError("it can't say which tree is which")

    _record(connection, asked, "", json.dumps(data))


def lost(connection: Connection, problem: str, asked: float) -> None:
    _record(connection, asked, problem)


def forget(connection: Connection) -> None:
    shutil.rmtree(connection.folder, ignore_errors=True)


def _offline(contact: abc.Mapping[str, Any], now: float) -> str:
    if problem := contact.get("problem"):
        return str(problem)

    return "" if now - contact.get("heard", 0.0) < STALE_SECONDS else "no word from it"


def _saved(connection: Connection) -> tuple[Grove, dict[str, Any]] | None:
    path = connection.folder / "grove.json"
    try:
        return _parsed(path, path.stat().st_mtime_ns)
    except OSError:
        return None


def name(connection: Connection) -> str:
    saved = _saved(connection)
    return called(connection, saved[1] if saved else {})


def named(wanted: str) -> list[Connection]:
    """The connections *wanted* names, by id, address or name."""
    address = wanted.strip().rstrip("/").lower()
    return [c for c in connections.listed() if wanted in (c.id, name(c)) or c.url == address]


def read(now: float | None = None) -> list[Remote]:
    """Each connected grove that has ever answered."""
    now = time.time() if now is None else now
    found = []
    for connection in connections.listed():
        if parsed := _saved(connection):
            contact = _contact(connection)
            found.append(
                Remote(connection, *parsed, contact.get("heard", 0.0), _offline(contact, now))
            )
    return found


def version(now: float) -> tuple[tuple[str, int, str], ...]:
    """Changes whenever what `read` gives does, but for when each grove was last heard."""
    found = []
    for connection in connections.listed():
        try:
            changed = (connection.folder / "grove.json").stat().st_mtime_ns
        except OSError:
            changed = 0
        found.append((connection.id, changed, problem(connection, now)))
    return tuple(found)


def problem(connection: Connection, now: float) -> str:
    """Why *connection* is offline, or ""."""
    return _offline(_contact(connection), now)
