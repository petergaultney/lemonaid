"""Urgent mail for a busy Codex lemon: steer it into the running turn, else queue it.

With `[codex] steer_urgent_mail` on, mail sent with `tell --urgent` to a lemon on Codex's
shared daemon goes into its running turn, which reads it at its next model request
instead of after the turn ends. A refusal, an idle thread or a lemon on its own server
gets the normal queue. Every steer sent is held (`steered.Unsettled`) until `settle`
learns whether its turn read it, since an accepted steer is dropped if the turn ends
first; only then is it queued, and never twice.
"""

import dataclasses
import hashlib
import time
from collections import abc

from ..config import load_config
from ..harness.codex import steering
from ..log import get_logger
from . import steered

_log = get_logger("messages.codex_urgent")

_KEEP_SETTLING = 24 * 3600.0  # seconds a service stays up for one unsettled steer


def client_id(messages: abc.Iterable[str]) -> str:
    """The same for the same messages, so a retry of one steer can be recognized."""
    return "lemonaid-" + hashlib.sha256("\n".join(sorted(messages)).encode()).hexdigest()[:24]


def _fall_back(record: steered.Unsettled, queue: abc.Callable[[], None]) -> None:
    """*queue* the text of a steer no turn will read. Raises RuntimeError, leaving the
    record as it was.

    Marked QUEUEING first: a process stopped before the release leaves the record
    unconfirmed for good instead of queueing the text again.
    """
    steered.hold(dataclasses.replace(record, state=steered.State.QUEUEING))
    try:
        queue()
    except RuntimeError:
        steered.hold(record)
        raise

    steered.release(record)


def deliver(
    thread: str,
    text: str,
    messages: abc.Sequence[str],
    queue: abc.Callable[[str], None],
    settler: abc.Callable[[], None],
) -> steering.Steer:
    """Steer *text*, which carries *messages* (IDs), into *thread*'s running turn, or
    *queue* it. A steer is recorded before it is sent and held for `settle`, so this calls
    *settler*, which must see that a delivery service runs. Raises RuntimeError from
    *queue*, with nothing recorded."""
    where = steering.address(thread) if load_config().codex.steer_urgent_mail else ""
    turn = steering.running_turn(where, thread) if where else ""
    if not turn:
        queue(text)
        return steering.Steer.NOT_SENT

    client = client_id(messages)
    record = steered.Unsettled(
        thread, where, turn, client, text, tuple(messages), steered.State.SENT
    )
    with steered.locked():
        steered.hold(record)
        settler()
        outcome = steering.steer(where, thread, turn, text, client)
        if outcome is steering.Steer.NOT_SENT:
            try:
                _fall_back(record, lambda: queue(text))
            except RuntimeError:
                steered.withdraw(record)
                raise

            return outcome

        if outcome is steering.Steer.STEERED:
            steered.hold(dataclasses.replace(record, state=steered.State.ACCEPTED))
    _log.info("steered %s into thread %s, turn %s (%s)", ", ".join(messages), thread, turn, outcome)
    return outcome


def _fresh(record: steered.Unsettled) -> bool:
    return time.time() - record.at < _KEEP_SETTLING


def holding() -> bool:
    """Whether a held steer still needs a delivery service to settle it."""
    return any(
        record.state is not steered.State.QUEUEING and _fresh(record)
        for record in steered.unsettled()
    )


def _settle_one(record: steered.Unsettled, queue: abc.Callable[[str, str], None]) -> bool:
    """Whether *record* is still held and needs settling."""
    found = steering.settle(record.address, record.thread, record.client, record.turn)
    if found is steering.Settled.IN:
        steered.mark_read(record.messages)
        steered.release(record)
        _log.info("steer %s reached thread %s", record.client, record.thread)
        return False

    if found is steering.Settled.UNKNOWN:
        return _fresh(record)

    try:
        _fall_back(record, lambda: queue(record.thread, record.text))
    except RuntimeError as error:
        _log.warning("could not queue unsteered %s: %s", record.client, error)
        return True

    _log.info("steer %s missed thread %s; queued it", record.client, record.thread)
    return False


def settle(queue: abc.Callable[[str, str], None]) -> bool:
    """Settle every held steer: mark its messages read if a turn took them, or
    `queue(thread, text)` them once the turn ended without them. Whether a service should
    keep settling.

    A steer still unsettled after `_KEEP_SETTLING` stays held, so its receipt still says
    so, but no longer keeps a service running. So does one whose queue may have been cut
    off (QUEUEING), which is never queued again.
    """
    keep = False
    for each in steered.unsettled():
        with steered.locked():
            record = steered.current(each)  # its sender may have changed it meanwhile
            if record is None or record.state is steered.State.QUEUEING:
                continue

            keep = _settle_one(record, queue) or keep
    return keep
