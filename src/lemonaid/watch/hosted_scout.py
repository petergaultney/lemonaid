"""One lemon's push scout, run as a thread of the scout host until its session or brief ends."""

import contextlib
import functools
import time
import typing as ty
from collections import abc
from pathlib import Path

from .. import slots
from ..brief import attached, identity
from ..harness.claude import session_socket
from ..harness.openclaw import sessions
from ..hooks import session_gate
from ..inbox import db
from ..launch.restart import gates
from ..log import get_logger
from ..messages import store, waiter
from . import (
    attachment,
    batch_wait,
    codex_scout,
    cursors,
    delivery,
    notes,
    openclaw_scout,
    own_edits,
    pr_poller,
    push_scout,
    scout_failures,
    scout_roster,
    turns,
    wait_state,
    waiter_lock,
    waits,
)

_log = get_logger("watch.hosted_scout")

Outcome = ty.Literal["ended", "retry", "stopped"]  # ended: its registration is done with


def _brief(channel: str, lemon_id: str) -> Path | None:
    with db.connect() as conn:
        path = attached.by_channel(conn, [channel]).get(channel)
    if path is None or identity.from_path(path) != lemon_id:
        return None

    return path


class _Harness(ty.NamedTuple):
    output: delivery.Deliver
    alive: abc.Callable[[], bool]
    writer: str
    session: session_socket.Session | None
    sources: tuple[tuple[Path, ...], tuple[int, ...]] = ((), ())  # whose changes wake the scout
    latest_turn: turns.Turns | None = None  # holds batches while the lemon is mid-turn
    queued: bool = False  # delivery only queues the batch for the lemon's next turn
    edits_by_turn: bool = False  # no hook records its own edits, so its turns' changes count


def _harness(registration: scout_roster.Registration) -> _Harness | str:
    """How to deliver to the lemon's harness, or why it can't be."""
    if thread := registration.thread:
        if problem := delivery.codex_setup_problem(delivery.codex_executable(thread)):
            return problem

        alive, pids = codex_scout.liveness(thread)
        return _Harness(
            codex_scout.to_thread(thread),
            alive,
            f"codex-{thread}",
            None,
            ((), pids),
            queued=True,
        )

    if registration.channel.startswith(sessions.PREFIX):
        found = openclaw_scout.harness(registration.channel)
        return _Harness(
            found.deliver,
            found.alive,
            found.writer,
            None,
            latest_turn=found.latest_turn,
            edits_by_turn=found.edits_by_turn,
        )

    session = push_scout.session(registration.channel.removeprefix("claude:"), wait=30)
    if problem := push_scout.problem(session):
        return problem

    assert session is not None  # problem() names a missing session
    return _Harness(
        push_scout.to_session(session),
        functools.partial(push_scout.serving, session),
        own_edits.claude_writer(session.session_id),
        session,
        ((session_socket.claude_dir() / "sessions" / f"{session.pid}.json",), (session.pid,)),
    )


def _notes_harness(registration: scout_roster.Registration) -> str:
    if registration.thread:
        return "codex"

    return "openclaw" if registration.channel.startswith(sessions.PREFIX) else "claude"


def run(
    registration: scout_roster.Registration,
    stopping: abc.Callable[[], bool],
    pacing: waits.Waits = waits.TIMERS,
) -> Outcome:
    """Deliver batches until the lemon is gone (ended) or *stopping* says so (stopped).

    `retry` means it could not run now: another waiter holds the lemon's lock, or
    delivery failed. Undelivered changes stay pending for the next attempt.
    """
    lemon_id, channel = registration.lemon_id, registration.channel
    told_to_stop = stopping

    def stopping() -> bool:
        """Also checked on the wake its registration's removal or replacement causes."""
        return told_to_stop() or scout_roster.read(lemon_id) != registration

    try:
        with pacing.slots:
            path = _brief(channel, lemon_id)
    except (OSError, ValueError) as error:
        _log.warning("no scout for %s: %s", lemon_id, error)
        return "retry"

    if path is None:
        _log.info(
            "no scout for %s: no brief with that Lemon-ID is attached to %s", lemon_id, channel
        )
        return "ended"

    # Finding a Claude lemon's session can wait for it to start, so that takes no slot.
    with pacing.slots if registration.thread else contextlib.nullcontext():
        harness = _harness(registration)
    if isinstance(harness, str):
        _log.info("no scout for %s: %s", lemon_id, harness)
        if not registration.thread:
            return "ended"

        scout_failures.record(lemon_id, harness)
        return "retry"

    settles_at = time.monotonic() + scout_failures.SETTLED_SECONDS

    def still() -> bool:
        nonlocal settles_at
        if time.monotonic() >= settles_at:
            settles_at = float("inf")
            scout_failures.clear(lemon_id)
        return not stopping() and harness.alive() and attachment.holds(path, channel, harness.alive)

    def output(message: str) -> None:
        with slots.yielded():
            harness.output(message)
        scout_failures.clear(lemon_id)

    wait_state.lock_path(lemon_id).parent.mkdir(parents=True, exist_ok=True)
    lock = waiter_lock.acquire(wait_state.lock_path(lemon_id), grace=5)  # an old scout exits
    if lock is None:
        return "retry"

    mailbox = store.mailbox_for_id(lemon_id)
    session_gate.mark(own_edits.root(), harness.writer, path)
    try:
        wait_state.clear_delivery(lemon_id)
        with (
            waiter.armed(mailbox),
            push_scout.logged(lemon_id, harness.session, stopping)
            if harness.session
            else contextlib.nullcontext(),
            pacing.slots,
        ):
            if harness.session:
                push_scout.announce(harness.session)
            pr_poller.ensure_running()
            while still():
                batch_wait.wait(
                    path,
                    mailbox,
                    cursors.root() / lemon_id,
                    harness.writer,
                    gates.deliver(channel, output),
                    still,
                    cwd=Path(registration.cwd),
                    notes=notes.reader(notes.default_dir(), _notes_harness(registration)),
                    restart_requested=stopping,
                    beat=functools.partial(wait_state.beat, lemon_id),
                    pacing=pacing,
                    harness=(
                        (*harness.sources[0], scout_roster.path(lemon_id)),
                        harness.sources[1],
                    ),
                    latest_turn=harness.latest_turn,
                    edits_by_turn=harness.edits_by_turn,
                    queued=harness.queued,
                )
    except waiter.AlreadyArmed as error:
        _log.info("scout for %s waits: %s", lemon_id, error)
        return "retry"
    except ValueError as error:  # a restart holds delivery
        _log.info("scout for %s waits: %s; undelivered changes stay pending", lemon_id, error)
        return "retry"
    except (delivery.Failed, OSError) as error:
        failure = scout_failures.record(lemon_id, str(error))
        _log.warning(
            "scout for %s failed: %s; undelivered changes stay pending",
            lemon_id,
            scout_failures.describe(failure),
        )
        return "retry"
    finally:
        wait_state.clear_delivery(lemon_id)
        lock.close()
    if stopping():
        return "stopped"

    _log.info("scout for %s ended: its harness or its brief's attachment is gone", lemon_id)
    return "ended"
