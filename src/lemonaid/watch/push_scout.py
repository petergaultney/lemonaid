"""A Claude lemon's scout: `lemonaid watch --self --push`, for as long as its session runs.

It delivers each batch of `watch --self` through the session's inbox socket instead of
exiting with it, so the lemon keeps no background task. The scout runs in the scout host
(`scout_host`); it holds the same lock as `watch --self`, so the Stop check counts it as
the lemon's waiter, and a second one for the same Lemon-ID refuses to start.
"""

import contextlib
import logging
import os
import pathlib
import time
from collections import abc

from .. import dev_sandbox
from ..harness.claude import inbound, session_socket
from ..inbox.channel import channel_id
from ..log import get_logger
from . import (
    batch_text,
    deaf_waiter,
    delivery,
    registry,
    scout_roster,
    scout_start,
    stop_sender,
    wait_state,
)

_log = get_logger("watch.push_scout")

FLAG = "--push"
RESTART_WAIT = 60.0  # the host takes up to 40s to stop its scouts, then re-execs
_NEXT = "pushes the next batch into this session"


def session(session_id: str, wait: float = 0) -> session_socket.Session | None:
    """The live session, waiting up to *wait* seconds for a starting one to list itself."""
    deadline = time.monotonic() + wait
    while (found := session_socket.find(session_id)) is None and time.monotonic() < deadline:
        time.sleep(0.5)
    return found


def problem(entry: session_socket.Session | None) -> str:
    """Why a scout can't push into *entry*, or ""."""
    if entry is None:
        return "no running Claude session with an inbox socket"

    if why := dev_sandbox.refusal((entry.pid,)):
        return why

    if job := session_socket.parked(entry):
        return session_socket.parked_reason(job)

    if not inbound.session_accepts(entry):
        return 'the session would hold pushed messages; set "crossSessionInbound": "accept"'

    return ""


def serving(entry: session_socket.Session) -> bool:
    """Whether *entry* still runs its conversation in its pane, so a push starts a turn."""
    return session_socket.alive(entry) and not session_socket.parked(entry)


def to_session(entry: session_socket.Session) -> delivery.Deliver:
    def deliver(message: str) -> None:
        try:
            session_socket.send(
                entry,
                batch_text.compose(message, _NEXT),
            )
        except session_socket.Refused as error:
            raise delivery.Failed(f"Claude session refused the batch ({error})") from error

    return deliver


def _announced_marker(session_id: str) -> pathlib.Path:
    return scout_roster.log_path().parent / "announced" / session_id


def announce(entry: session_socket.Session) -> None:
    """Tell the lemon its scout is delivering, once per session; a restarted scout stays quiet."""
    marker = _announced_marker(entry.session_id)
    if marker.exists():
        return

    try:
        session_socket.send(
            entry,
            f"lemonaid push scout started: batches and messages now arrive in this session through "
            f"its socket ({entry.socket}). lemonaid is watching for you.",
        )
    except session_socket.Refused as error:
        _log.warning("could not announce the scout to %s: %s", entry.session_id, error)
        return

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def not_pushing(session_id: str, lemon_id: str) -> str:
    """The loud notice for a lemon whose batches and messages will not be pushed, or "" if a waiter reads them."""
    if wait_state.is_armed(lemon_id):
        return ""

    why = problem(session(session_id)) or f"its scout did not start; see {scout_roster.log_path()}"
    return (
        f"lemonaid is NOT pushing batches or messages into this session ({why}). "
        "Messages reach you only while a background waiter runs, so you must run it."
    )


def _scout_channels(lemon_id: str) -> set[str]:
    return {w.channel for w in registry.running_for("wait", lemon_id) if FLAG in w.command.split()}


def running(lemon_id: str, session_id: str = "") -> bool:
    """Whether a scout runs for the lemon, pushing into *session_id* when one is named."""
    channels = _scout_channels(lemon_id)
    return channel_id("claude", session_id) in channels if session_id else bool(channels)


def _ended(entry: session_socket.Session, restarting: bool) -> str:
    if restarting:
        return "restarting on request"

    if not session_socket.alive(entry):
        return "session ended"

    job = session_socket.parked(entry)
    return f"session parked; {session_socket.parked_reason(job)}" if job else "brief detached"


@contextlib.contextmanager
def logged(
    lemon_id: str,
    entry: session_socket.Session,
    restarting: abc.Callable[[], bool] = lambda: False,
) -> abc.Iterator[None]:
    """One line when the scout starts and one when it exits, saying whether the exit was normal.

    Normal: its session ended or was parked in a background job, its brief was detached, it
    is restarting on request (see `restart`), or `lemonaid watch stop` stopped it.
    A scout killed outright logs only its start line.
    """
    fields = f"lemon={lemon_id} session={entry.session_id} pid={os.getpid()}"
    _log.info("push scout started: %s", fields)
    try:
        yield
    except SystemExit as stop:  # SIGTERM, raised by the registry's handler
        requested = stop_sender.requested(registry.entry(os.getpid()))
        reason = "lemonaid watch stop" if requested else "SIGTERM from outside lemonaid"
        _exit(fields, f"{reason} (code {stop.code})", requested)
        raise
    except KeyboardInterrupt:
        _exit(fields, "interrupted", True)
        raise
    except BaseException as error:
        _exit(fields, f"{type(error).__name__}: {error}", False)
        raise
    else:
        _exit(fields, _ended(entry, restarting()), True)


def _exit(fields: str, reason: str, normal: bool) -> None:
    _log.log(
        logging.INFO if normal else logging.WARNING,
        "push scout exited %s: %s %s",
        "normally" if normal else "abnormally",
        fields,
        f"reason={reason!r}",
    )


def _hosted(lemon_id: str, channel: str, grace: float, restart_wait: float) -> bool:
    deadline = time.monotonic() + grace
    restart_deadline = time.monotonic() + restart_wait
    while channel not in _scout_channels(lemon_id) or not wait_state.is_armed(lemon_id):
        now = time.monotonic()
        if now < restart_deadline and scout_roster.host_coming():
            deadline = max(deadline, now + grace)  # the grace counts from when the host runs
        elif now >= deadline:
            return False

        time.sleep(0.1)
    return True


def attempt(
    session_id: str,
    lemon_id: str,
    grace: float = 3.0,
    wait: float = 0,
    restart_wait: float = RESTART_WAIT,
) -> str:
    """Have the scout host push into *session_id* for the lemon unless a waiter it armed itself runs; why none does now, or "".

    A scout still pushing into the lemon's previous session (before `/clear` or a resume)
    is replaced: the new registration stops a hosted one, and an older scout process exits
    once it notices its session is gone. While a host is restarting or starting, waits up to
    *restart_wait* seconds for it, then *grace* more for it to start the scout.
    """
    unarmed = f"the scout did not take its lock; see {scout_roster.log_path()}"
    channel = channel_id("claude", session_id)
    deaf_waiter.clear(lemon_id, channel)
    scouts = _scout_channels(lemon_id)
    if wait_state.is_armed(lemon_id) and (channel in scouts or not scouts):
        return ""

    entry = session(session_id, wait)
    if why := problem(entry):
        _log.info("no push scout for %s: %s", lemon_id, why)
        return why

    assert entry is not None  # problem() names a missing session
    try:
        if why := scout_start.host(lemon_id, channel, "", entry.cwd):
            return why
    except OSError as error:
        _log.warning("could not start a push scout for %s: %s", lemon_id, error)
        return unarmed

    if _hosted(lemon_id, channel, grace, restart_wait):
        return ""

    _log.warning(
        "push scout for %s did not start within %ss; see %s",
        lemon_id,
        grace,
        scout_roster.log_path(),
    )
    return problem(session(session_id)) or unarmed


def ensure(
    session_id: str,
    lemon_id: str,
    grace: float = 3.0,
    wait: float = 0,
    restart_wait: float = RESTART_WAIT,
) -> bool:
    """Whether a waiter now runs for the lemon, after an `attempt` at one."""
    return not attempt(session_id, lemon_id, grace, wait, restart_wait)


def start(session_id: str, lemon_id: str) -> int:
    """`watch --self --push`: the exit code, after saying what now runs."""
    if why := attempt(session_id, lemon_id):
        print(f"not started: {why}")
        return 2

    print("push scout running" if running(lemon_id) else "watcher running")
    return 0
