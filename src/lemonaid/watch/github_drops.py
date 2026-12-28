"""When this machine last lost its connection to GitHub, shared by every reader.

A flapping connection fails some reads and answers others, so one lemon's own reads can't
tell a recovery from a lull. Every `gh` call is recorded here as answered or failed (no
answer, or a server error), and `calm` says how long there has been no drop.

- One lone failure is not a drop, since a healthy connection has those too: a drop is a
  second failure within `_WINDOW` seconds of another.
- A query that always fails, such as one too heavy for GitHub, says nothing about the
  connection. So a failure doesn't count while other queries have been answered within
  `_KNOWN_GOOD` seconds and this one hasn't.
"""

import hashlib
import json
import time
import typing as ty
from collections import abc
from pathlib import Path

from . import cursors, waiter_lock

_WINDOW = 300.0
_KNOWN_GOOD = 1800.0  # longer than watches poll, so a slow healthy one still vouches for GitHub


class Drop(ty.NamedTuple):
    wall: float  # time.time()
    awake: float  # time.monotonic(), which stops while the computer sleeps


def _path() -> Path:
    return cursors.root().parent / "github" / "drops.json"


def _saved() -> dict:
    try:
        return json.loads(_path().read_text())
    except (OSError, ValueError):
        return {}


def _after_answer(saved: dict, query: str, now: Drop) -> dict:
    good = {q: at for q, at in saved.get("good", {}).items() if now.wall - at < _KNOWN_GOOD}
    return {**saved, "good": {**good, query: now.wall}}


def _after_failure(saved: dict, query: str, now: Drop) -> dict:
    good = {q for q, at in saved.get("good", {}).items() if now.wall - at < _KNOWN_GOOD}
    if good and query not in good:
        return saved

    paired = 0 <= now.wall - saved.get("failed", float("-inf")) < _WINDOW
    dropped = {"dropped": now.wall, "dropped_awake": now.awake} if paired else {}
    return {**saved, "failed": now.wall, **dropped}


def _record(args: list[str], after: abc.Callable[[dict, str, Drop], dict]) -> None:
    query = hashlib.sha1("\0".join(args).encode()).hexdigest()[:12]
    with waiter_lock.locked(_path().with_suffix(".lock")):
        now = Drop(time.time(), time.monotonic())
        cursors.write_json(_path(), after(_saved(), query, now))


def answered(args: list[str]) -> None:
    """Record that GitHub answered the `gh api` call with these arguments."""
    _record(args, _after_answer)


def failed(args: list[str]) -> None:
    _record(args, _after_failure)


def latest() -> Drop | None:
    saved = _saved()
    return Drop(saved["dropped"], saved["dropped_awake"]) if "dropped" in saved else None


def calm(drop: Drop | None, awake: float) -> float:
    """Awake seconds since *drop*; infinite with none, or one from before a restart."""
    return awake - drop.awake if drop and awake >= drop.awake else float("inf")
