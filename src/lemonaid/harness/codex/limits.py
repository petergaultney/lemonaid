"""The Codex account's rate-limit windows, as Codex reports them.

The Codex service (`service.py`) re-reads them while someone asks and keeps them in a file,
so an inbox that polls them doesn't start an app-server each time.
"""

import contextlib
import fcntl
import json
import os
import tempfile
import time
import typing as ty
from collections import abc
from pathlib import Path

from ...log import get_logger
from ...watch import scout_start
from . import app_server, snapshot

_log = get_logger("codex.limits")
_TIMEOUT = 10.0


class Window(ty.NamedTuple):
    name: str  # "primary" or "secondary"
    used_percent: float
    resets_at: int  # Unix seconds
    minutes: int


def _path() -> Path:
    return snapshot.root() / "limits.json"


def _asked_path() -> Path:
    return snapshot.root() / "limits-asked"


def asked() -> float:
    """When someone last asked for the limits (Unix seconds), 0 if never."""
    try:
        return _asked_path().stat().st_mtime
    except OSError:
        return 0.0


def refresh(server: app_server.Server) -> list[Window]:
    """The limits, just read from *server* and kept for `windows`. None are kept when Codex
    answers with an error, as it does for a login that has no limits."""
    [reply] = server.ask([("account/rateLimits/read", {})], _TIMEOUT)
    if "error" in reply:
        _log.warning("codex reported no rate limits: %s", reply["error"])
    limits = reply.get("result", {}).get("rateLimits") or {}
    found = [
        Window(name, float(w["usedPercent"]), int(w["resetsAt"]), int(w["windowDurationMins"]))
        for name in ("primary", "secondary")
        if (w := limits.get(name))
    ]
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(found, f)
    os.replace(f.name, path)
    return found


def _kept() -> list[Window] | None:
    """None when the service hasn't read them lately."""
    try:
        if time.time() - _path().stat().st_mtime > snapshot.STALE:
            return None

        return [Window(*window) for window in json.loads(_path().read_text())]
    except (OSError, ValueError, TypeError) as error:
        _log.debug("no kept rate limits: %s", error)
        return None


@contextlib.contextmanager
def _turn() -> abc.Iterator[bool]:
    """Whether the caller may start a Codex to ask: one process at a time, once per
    `snapshot.STALE`, whatever came of it. Waits for the process whose turn it is."""
    with (snapshot.root() / "limits-turn").open("a") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)
        now, found = time.time(), os.fstat(turn.fileno())
        mine = found.st_size == 0 or now - found.st_mtime >= snapshot.STALE
        if mine:
            turn.truncate(0)
            turn.write(f"pid {os.getpid()}\n")
            turn.flush()
        yield mine


def _ask() -> list[Window]:
    with _turn() as mine:
        if (kept := _kept()) is not None:
            return kept  # another process asked while this one waited

        found = app_server.once(refresh, "rate limits", None, _TIMEOUT) if mine else None
    if found is None:
        return []

    scout_start.ensure_host()  # so the service reads them from now on
    return found


def windows() -> list[Window]:
    """Empty when Codex can't be asked, or wasn't because it lately didn't answer, or
    reports no limits."""
    try:
        snapshot.root().mkdir(parents=True, exist_ok=True)
        _asked_path().touch()
    except OSError as error:
        _log.warning("could not record a question about rate limits: %s", error)
    if (kept := _kept()) is not None:
        return kept

    try:
        return _ask()
    except OSError as error:
        _log.warning("could not take a turn to ask about rate limits: %s", error)
        return []
