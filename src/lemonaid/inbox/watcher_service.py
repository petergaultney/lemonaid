"""The session watcher as a scout host service, so one runs per lemonaid home whatever shows lemons.

The watcher archives a lemon's row once its pane or harness is gone, marks lemons lost with
their terminal server, and starts automatic restores. Every view that shows lemons (the inbox,
the grove, the stand) calls `ensure` as it reads them, which starts the scout host if none
runs; the host's lock keeps it to one. While this service runs, the host does not exit idle,
except in a home redirected away from the live one (a demo, a test, a worktree's scratch
database): that host exits once its scouts and other services are idle, and the next view
that calls `ensure` starts it again.
"""

import json
import os
import threading
import typing as ty
from collections import abc
from pathlib import Path

from .. import config
from ..brief import status as brief_status
from ..home import redirects
from ..lemon_watchers import stop_unified_watcher
from ..watch import host_services, registry, scout_start
from . import session_watcher

_T = ty.TypeVar("_T")

OFF = "LEMONAID_NO_SESSION_WATCHER"  # set, a host runs no watcher: for a test that runs its own


def _detached_path() -> Path:
    return registry.root() / "detached-lemons.json"


def detached() -> frozenset[str]:
    """Channels whose brief protects them from archiving and whose pane the watcher can't find."""
    try:
        return frozenset(json.loads(_detached_path().read_text()))
    except (OSError, ValueError):
        return frozenset()


def _record_detached(channels: set[str]) -> None:
    if channels == detached():
        return

    path = _detached_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(sorted(channels)))
    os.replace(partial, path)


def _status_reader() -> abc.Callable[[Path], str]:
    """A brief's Status, read again only when its file changes: the watcher asks every poll."""
    read: dict[Path, tuple[int, int, str]] = {}

    def status(path: Path) -> str:
        try:
            stat = path.stat()
            cached = read.get(path)
            if cached and cached[:2] == (stat.st_mtime_ns, stat.st_size):
                return cached[2]

            found = brief_status.split(path.read_text()).status or ""
        except OSError:
            read.pop(path, None)
            return ""

        read[path] = (stat.st_mtime_ns, stat.st_size, found)
        return found

    return status


def _config_stamp() -> tuple[int, int] | None:
    try:
        stat = config.get_config_path().stat()
    except OSError:
        return None

    return stat.st_mtime_ns, stat.st_size


def service() -> host_services.Service:
    """The watcher, started again on the new settings whenever the config file changes."""
    if os.environ.get(OFF):
        return host_services.Service(lambda quitting: 0, lambda: None, lambda: False)

    status = _status_reader()
    started = [_config_stamp()]
    session_watcher.start(config.load_config(), status, _record_detached)

    def tick(_quitting: threading.Event) -> int:
        if (stamp := _config_stamp()) != started[0] and stop_unified_watcher():
            started[0] = stamp
            session_watcher.start(config.load_config(), status, _record_detached)

        return 0 if redirects.redirected() else 1

    return host_services.Service(tick, stop_unified_watcher, lambda: False)


def ensure() -> None:
    scout_start.ensure_host()


def ensuring(load: abc.Callable[[], _T]) -> abc.Callable[[], _T]:
    """*load*, made to call `ensure` first, for a view that reads lemons on each refresh."""

    def ensured() -> _T:
        ensure()
        return load()

    return ensured
