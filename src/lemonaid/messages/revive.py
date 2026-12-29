"""Bring back a lemon that won't read its mailbox, in the terminal it ran in, at most so often.

A dead lemon is resumed in a new window; an idle one with no waiter has the
prompt typed into it. Both `tell`'s autoresume and `lemon resume` start
lemons through here, so both count against the same limit.
"""

import time
import typing as ty
from pathlib import Path

from ..config import Config
from ..front_end import location, pick, reach
from ..inbox import db, ended
from ..launch.restart import native, state
from ..lemon_watchers import owners as lemon_owners
from ..restore import auto
from . import resume_log, start_lock, wake

STARTED = "started"
STARTING = "starting"  # a start in the last minute may still be coming up
CRASH_LOOPING = "crash-looping"  # started too often recently
FAILED = "failed"


class Outcome(ty.NamedTuple):
    kind: str
    why: str = ""  # for FAILED


def bring_back(row: db.Notification, start: bool, config: Config, text: str, held: str = "") -> str:
    """Resume (*start*) or prompt *row*'s lemon on *text*. Returns why not, or "".

    A resume starts the lemon in *held*, the pane its session recreation left for it, if
    there is one.
    """
    if why := reach.outside(row):
        return why

    terminal = location.of(row.metadata, row.switch_source).front_end
    found = pick.named(terminal)
    if found and start and found.start:
        return found.start(row, config, text, held)

    if found and not start and found.prompt:
        return found.prompt(row, config, text)

    by_hand = wake.resume_line(row, config)
    return (
        f"lemonaid can't {'start' if start else 'prompt'} a lemon in "
        f"{terminal or 'this terminal'}"
        + (f"; it resumes with: {by_hand}" if start and by_hand else "")
    )


def _taken(row: db.Notification) -> str:
    """Why *row*'s lemon, found dead by the caller, must not be started now, or "": a
    restore is bringing it back, or its own process runs again since the caller looked.

    Asked under its start lock, which restore holds through each start. The process is
    asked rather than the row: a harness that starts again re-registers its row without
    any timestamp moving, and a tty alone may be another lemon's.
    """
    with db.connect() as conn:
        now = db.get_by_channel(conn, row.channel, unread_only=False)
    if now is None:
        return ""

    owners = lemon_owners.running()
    if owners is not None and lemon_owners.ttys(now, owners):
        return "it came back after it was found dead"

    if ended.revivable(now.metadata) and auto.running():
        return "a restore is bringing it back"

    return ""


def _revive(
    row: db.Notification, mailbox: Path, dead: bool, config: Config, text: str, held: str
) -> Outcome:
    """Resume *row*'s lemon if *dead*, else prompt it, unless the start log says not to.

    A lemon found dead soon after its last start counts that start as failed.
    """
    now, log = time.time(), resume_log.entries(mailbox)
    if resume_log.starting(log, now):
        return Outcome(STARTING)

    if dead and resume_log.died_quickly(log, now):
        resume_log.record(mailbox, resume_log.FAILED)
        log = resume_log.entries(mailbox)
    if resume_log.within(log, now, config.messages.autoresume_window) >= (
        config.messages.autoresume_max
    ):
        return Outcome(CRASH_LOOPING)

    if why := bring_back(row, dead, config, text, held):
        return Outcome(FAILED, why)

    resume_log.record(mailbox)
    with db.connect() as conn:
        db.hold_snooze_through_turns(conn, row.id)
    return Outcome(STARTED)


def revive(
    row: db.Notification, mailbox: Path, dead: bool, config: Config, text: str, held: str = ""
) -> Outcome:
    """Resume *row*'s lemon if *dead*, else prompt it, unless the start log says not to.

    *held* is the pane that the caller's session recreation left for the lemon, or "".
    A refused start leaves it a plain shell, and no later start takes it.
    """
    with start_lock.held(row.channel), state.admission(row.channel) as allowed:
        if not allowed:
            return Outcome(STARTING, "restart in progress")

        if dead and (why := _taken(row)):
            return Outcome(STARTING, why)

        if dead and native.recovery_required(row.channel):
            return Outcome(
                FAILED,
                state.inspection(row.channel),
            )

        return _revive(row, mailbox, dead, config, text, held)
