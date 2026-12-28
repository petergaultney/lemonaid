"""Keeping each connected grove's snapshot current, as a scout host service, so one stream per
grove serves every view on this machine."""

import threading
import time
from dataclasses import dataclass, field

from ..log import get_logger
from ..watch import host_services
from . import connections, snapshots, stand_client
from .connections import Connection

_log = get_logger("remote_groves")
_POLL_SECONDS = 5.0  # between looks at a stand with no stream to spare
_RETRY_SECONDS = (2.0, 5.0, 15.0, 30.0)
_CHECK_SECONDS = 2.0  # between reads of the list of connections


@dataclass
class _Following:
    connection: Connection
    stop: threading.Event = field(default_factory=threading.Event)


def follow_once(connection: Connection, stop: threading.Event) -> None:
    """Follow *connection*'s grove until its stream ends; Refused or ValueError once it can't.

    Each sign of life from the stream has the grove fetched again, changed or not: the stream was
    let in once, and only a fetch shows that we still are and that our copy is the latest.
    """
    for _ in stand_client.signs(connection):
        if stop.is_set():
            return

        asked = time.time()
        snapshots.keep(connection, stand_client.grove(connection), asked)


def _lost(connection: Connection, problem: str) -> None:
    try:
        snapshots.lost(connection, problem, time.time())
    except OSError as error:  # the disk's trouble, not the grove's: its copy goes stale by itself
        _log.warning("can't record that %s is lost: %s", connection.url, error)


def _follow(following: _Following) -> None:
    connection, stop = following.connection, following.stop
    failures = 0
    while not stop.is_set():
        try:
            follow_once(connection, stop)
            failures = 0
            stop.wait(_POLL_SECONDS)
        except (stand_client.Refused, ValueError, OSError) as error:
            if stop.is_set():
                return

            if not failures:
                _log.warning("lost the grove at %s: %s", connection.url, error)
            _lost(connection, str(error))
            stop.wait(_RETRY_SECONDS[min(failures, len(_RETRY_SECONDS) - 1)])
            failures += 1


def _tick(following: dict[str, _Following], quitting: threading.Event) -> None:
    wanted = {} if quitting.is_set() else {c.id: c for c in connections.listed()}
    for id, each in list(following.items()):
        if wanted.get(id) != each.connection:
            each.stop.set()
            del following[id]
    for id, connection in wanted.items():
        if id not in following:
            following[id] = _Following(connection)
            threading.Thread(
                target=_follow, args=(following[id],), name=f"remote-grove-{id}", daemon=True
            ).start()


def service() -> host_services.Service:
    following: dict[str, _Following] = {}
    checked = [-float("inf")]

    def tick(quitting: threading.Event) -> int:
        if time.monotonic() - checked[0] >= _CHECK_SECONDS:
            checked[0] = time.monotonic()
            _tick(following, quitting)
        return 0  # the views that show the groves keep a host running

    def join() -> None:
        for each in following.values():
            each.stop.set()

    return host_services.Service(tick, join, lambda: False)
