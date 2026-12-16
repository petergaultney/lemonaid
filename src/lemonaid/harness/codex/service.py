"""The Codex service: one warm app-server in the scout host, keeping the snapshot current.

It re-reads every thread someone has asked about each `INTERVAL`, and the account's rate
limits while someone is asking for them, and sooner for something asked that it hasn't read.
It starts a new server when the old one dies or stops answering, when the `codex` executable
changes, so an upgraded Codex answers, and when Codex's login changes, so the limits are the
current account's. A question Codex didn't answer waits for the next refresh, and the rate
limits, which Codex reads over the network, for `snapshot.STALE`.

Codex searches its whole sessions folder for a thread that is gone, which costs far more than
reading one that isn't. So a thread read as gone is asked about again only each `GONE_AGAIN`,
or once a hook has run in it.

It keeps the host up for `KEEP_UP` after the last question, since with none asked there is
nothing to keep current.
"""

import dataclasses
import os
import shutil
import threading
import time
from collections import abc
from pathlib import Path

from ...log import get_logger
from ...watch import host_services
from . import app_server, daemon_setup, limits, snapshot, stored, thread_name

_log = get_logger("codex.service")

INTERVAL = 60.0
KEEP_UP = 600.0
GONE_AGAIN = 600.0
_STORES = 120.0  # seconds after a hook runs in a thread by which Codex has surely stored it
_LOOK = 5.0  # seconds between looks for new questions
_TIMEOUT = 30.0


@dataclasses.dataclass
class _State:
    server: app_server.Server | None = None
    codex: tuple[str, int, int] = ("", 0, 0)  # what it started: see `_codex`
    attempted: float = 0.0  # Unix seconds when the last refresh started, answered or not
    worker: threading.Thread | None = None
    tried: set[str] = dataclasses.field(default_factory=set)  # threads the last refresh asked
    gone: dict[str, float] = dataclasses.field(default_factory=dict)  # thread -> when last read so
    looked: float = 0.0  # Unix seconds of the last look for new questions
    recent: int = 0  # threads, and the rate limits, asked about within KEEP_UP, as of that look
    limits_tried: bool = False
    limits_failed: float = 0.0  # Unix seconds of the last time Codex didn't answer about them
    unavailable: bool = False  # Codex didn't start or answer about threads: don't stay up for it


def _mtime(path: str | Path) -> int:
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


def _codex() -> tuple[str, int, int]:
    """The `codex` on PATH, when it was installed, and when its login was last written."""
    path = shutil.which("codex") or ""
    return path, _mtime(path), _mtime(daemon_setup.codex_home() / "auth.json")


def _server(state: _State) -> app_server.Server | None:
    codex = _codex()
    if state.server is not None and (not state.server.alive() or codex != state.codex):
        state.server.close()
        state.server = None
    if state.server is None:
        state.server, state.codex = app_server.start(_TIMEOUT), codex
    return state.server


def _still_gone(gone: abc.Mapping[str, float], now: float) -> dict[str, float]:
    """Those of *gone* that needn't be asked about again yet."""
    return {
        thread: read
        for thread, read in gone.items()
        if now - read < GONE_AGAIN and read > snapshot.ran_at(thread) + _STORES
    }


def _refresh_threads(
    server: app_server.Server, threads: set[str], gone: abc.Mapping[str, float]
) -> dict[str, float] | None:
    """Those of *threads* that are gone, with when Codex last said so, given the ones already
    known to be; None when Codex didn't answer."""
    now = time.time()
    skipped = {t: read for t, read in _still_gone(gone, now).items() if t in threads}
    try:
        answers = stored.read(server, threads - skipped.keys(), _TIMEOUT) | dict.fromkeys(skipped)
    except (app_server.NoAnswer, OSError, ValueError, KeyError, TypeError) as error:
        _log.warning("codex app-server did not answer for %d threads: %s", len(threads), error)
        return None

    snapshot.write(answers)
    try:
        thread_name.catch_up(server, answers)
    except (app_server.NoAnswer, OSError, ValueError, KeyError, TypeError) as error:
        _log.warning("codex app-server did not take a thread name: %s", error)
    return {t: skipped.get(t, now) for t, answer in answers.items() if answer is None}


def _refresh(state: _State, threads: set[str], with_limits: bool) -> None:
    # Tried, answered or not, so an unavailable Codex isn't new work.
    state.tried, state.limits_tried = threads, with_limits
    if (server := _server(state)) is None:
        state.unavailable = True
        return

    if threads:
        gone = _refresh_threads(server, threads, state.gone)
        if gone is None:
            server.close()
            state.server, state.unavailable = None, True
            return

        state.gone = gone
    state.unavailable = False
    if with_limits:
        try:
            limits.refresh(server)
        except (app_server.NoAnswer, OSError, ValueError, KeyError, TypeError) as error:
            _log.warning("codex app-server did not answer about rate limits: %s", error)
            server.close()
            state.server, state.limits_failed = None, time.time()


def _limits_wanted(state: _State, now: float) -> bool:
    return now - limits.asked() < KEEP_UP and now - state.limits_failed >= snapshot.STALE


def _new(state: _State, asked: abc.Mapping[str, float], limits_asked: bool) -> bool:
    """Whether something is asked about that the last refresh didn't ask Codex."""
    return not asked.keys() <= state.tried or (limits_asked and not state.limits_tried)


def tick(state: _State, quitting: threading.Event) -> int:
    """Start a refresh when one is due; how many things were asked about lately."""
    now = time.time()
    if quitting.is_set() or now - state.looked < _LOOK:
        return state.recent

    state.looked = now
    asked = snapshot.interest()
    limits_asked = _limits_wanted(state, now)
    # With no Codex to ask, the service doesn't keep the host up by itself.
    state.recent = (
        0
        if state.unavailable
        else limits_asked + sum(1 for when in asked.values() if now - when < KEEP_UP)
    )
    due = now - state.attempted >= INTERVAL or _new(state, asked, limits_asked)
    if (
        due
        and (asked or limits_asked)
        and not (state.worker is not None and state.worker.is_alive())
    ):
        state.attempted = now
        state.worker = threading.Thread(
            target=_refresh,
            args=(state, set(asked), limits_asked),
            name="codex-service",
            daemon=True,
        )
        state.worker.start()
    return state.recent


def service() -> host_services.Service:
    state = _State()

    def join() -> None:
        if state.worker is not None:
            state.worker.join(timeout=_TIMEOUT)
        if state.server is not None:
            state.server.close()

    return host_services.Service(
        lambda quitting: tick(state, quitting),
        join,
        lambda: _new(state, snapshot.interest(), _limits_wanted(state, time.time())),
    )
