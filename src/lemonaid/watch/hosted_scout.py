"""One lemon's push scout, run as a thread of the scout host until its session or brief ends."""

import contextlib
import functools
import time
import typing as ty
from collections import abc
from pathlib import Path

from .. import slots
from ..brief import attached, identity
from ..hooks import session_gate
from ..inbox import db
from ..launch.restart import gates
from ..log import get_logger
from ..messages import store, waiter
from . import (
    attachment,
    batch_wait,
    cursors,
    delivery,
    harness_scouts,
    notes,
    own_edits,
    pr_poller,
    scout_failures,
    scout_roster,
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

    kind, _ = harness_scouts.of(channel)
    with pacing.slots if kind.reaches_at_once else contextlib.nullcontext():
        reach = kind.reach(registration)
    if isinstance(reach, str):
        _log.info("no scout for %s: %s", lemon_id, reach)
        if not kind.retries:
            return "ended"

        scout_failures.record(lemon_id, reach)
        return "retry"

    settles_at = time.monotonic() + scout_failures.SETTLED_SECONDS

    def still() -> bool:
        nonlocal settles_at
        if time.monotonic() >= settles_at:
            settles_at = float("inf")
            scout_failures.clear(lemon_id)
        return not stopping() and reach.alive() and attached_here()

    def output(message: str) -> abc.Callable[[], None] | None:
        with slots.yielded():
            settle = reach.output(message)
        scout_failures.clear(lemon_id)
        return settle

    wait_state.lock_path(lemon_id).parent.mkdir(parents=True, exist_ok=True)
    lock = waiter_lock.acquire(wait_state.lock_path(lemon_id), grace=5)  # an old scout exits
    if lock is None:
        return "retry"

    mailbox = store.mailbox_for_id(lemon_id)
    session_gate.mark(own_edits.root(), reach.writer, path)
    try:
        wait_state.clear_delivery(lemon_id)
        with (
            attachment.checker(
                path, channel, reach.alive, polling=pacing.idle is None
            ) as attached_here,
            waiter.armed(mailbox),
            reach.logged(lemon_id, stopping),
            pacing.slots,
        ):
            reach.announce()
            pr_poller.ensure_running()
            while still():
                batch_wait.wait(
                    path,
                    mailbox,
                    cursors.root() / lemon_id,
                    reach.writer,
                    gates.deliver(channel, output),
                    still,
                    cwd=Path(registration.cwd),
                    notes=notes.reader(notes.default_dir(), kind.name),
                    restart_requested=stopping,
                    beat=functools.partial(wait_state.beat, lemon_id),
                    pacing=pacing,
                    harness=(
                        (*reach.sources[0], scout_roster.path(lemon_id)),
                        reach.sources[1],
                    ),
                    latest_turn=reach.latest_turn,
                    edits_by_turn=reach.edits_by_turn,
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
