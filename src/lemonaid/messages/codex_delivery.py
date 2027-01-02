"""Hand a mailbox message to a Codex thread, leaving it pending until Codex accepts it.

A busy thread may get it in its running turn instead (`codex_steer`).
"""

import contextlib
import datetime as dt
import os
import subprocess
import typing as ty
from collections import abc
from pathlib import Path

from .. import brief, daily_date, home
from ..config import load_config
from ..harness.codex import channels, outside, processes
from ..inbox import db
from ..inbox.channel import full_channel_id
from ..launch.restart import state
from . import codex_steer, receipts, store


def own_thread(channel: str) -> str:
    """This process's Codex thread, when the watched channel is that thread's own."""
    thread = os.environ.get("CODEX_THREAD_ID", "")
    if not thread:
        return ""
    return thread if channel == channels.channel(thread) else ""


def _with_status_note(mailbox: Path, message: str) -> str:
    """*message*, and a reminder when the recipient's brief waits on its user."""
    if brief.nudge.carries_note(message):
        return message

    with db.connect() as conn:
        path = brief.lemon.brief_of(conn, mailbox.name)  # a mailbox is named by its Lemon-ID
    reminder = brief.nudge.note(path.read_text()) if path and path.is_file() else ""
    return f"{message.rstrip()}\n\n{reminder}" if reminder else message


def _queue(thread: str, text: str) -> None:
    """Hand *text* to Codex's queue for *thread*. Raises RuntimeError."""
    if why := outside.refusal(thread):
        raise RuntimeError(f"Not queued into Codex thread {thread}: {why}")

    executable = processes.executable(thread) or "codex"  # PATH may have none that works
    try:
        result = subprocess.run(
            [executable, "queue", "--thread", thread, "--message", text],
            capture_output=True,
            text=True,
        )
    except OSError as error:
        raise RuntimeError(f"Could not run {executable} queue: {error}") from error

    if result.returncode != 0:
        raise RuntimeError(
            f"{executable} queue exited {result.returncode}:\n"
            + (result.stderr or result.stdout).strip()
        )


def _send(mailbox: Path, thread: str, found: tuple[Path, str]) -> codex_steer.Steered | None:
    """Steer *found* into *thread*'s running turn, or queue it and return None. The thread's
    first message of a day ends with `daily_date`'s line."""
    now, seen = dt.datetime.now(), daily_date.seen_path(full_channel_id("codex", thread))
    day_starts = load_config().inbox.day_starts
    date_line = daily_date.due(seen, now, day_starts)
    message = _with_status_note(mailbox, found[1])
    message = f"{message.rstrip()}\n\n{date_line}" if date_line else message
    steered = codex_steer.steer(
        thread, f"lemonaid message: {message.rstrip()}", lambda text: _queue(thread, text)
    )
    if date_line:
        daily_date.mark(seen, now, day_starts)
    return steered


def _settled(thread: str, message: str, steered: codex_steer.Steered) -> bool:
    if not codex_steer.due(message):
        return False

    if codex_steer.settled(steered, lambda text: _queue(thread, text)):
        codex_steer.release(message)
        return True

    codex_steer.checked(message)
    return False


def _handed(
    mailbox: Path, thread: str, found: tuple[Path, str], settler: abc.Callable[[], object]
) -> bool:
    """Whether *found* is now *thread*'s: queued, or steered into a turn that read it.

    A steer its turn may yet read is held (`codex_steer.hold`) with *found* still pending,
    and *settler* sees that a later delivery comes to settle it.
    """
    message = receipts.message_id(found[0])
    try:
        steered = codex_steer.held(message)
        if steered is not None:
            return _settled(thread, message, steered)

        steered = _send(mailbox, thread, found)
    except RuntimeError as error:
        raise RuntimeError(f"{error}\n{found[0].name} stays pending") from error

    if steered is None:
        return True

    codex_steer.hold(message, steered)
    settler()
    return False


def deliver_next(
    mailbox: Path,
    thread: str,
    settler: abc.Callable[[], object],
    while_current: abc.Callable[[], ty.ContextManager[bool]] = lambda: contextlib.nullcontext(True),
) -> tuple[Path, str] | None:
    """Hand the oldest pending message to `thread`, then move it to done/.

    Raises `RuntimeError` with the file still pending if `codex queue` fails.
    Returns None while another receiver holds the mailbox, so each message is
    handed out once. A process killed after Codex accepts the message but before the
    move delivers it again on the next watch. So does a recipient that stopped
    being current while the queue ran: the move happens inside `while_current`,
    only if it yields True, and otherwise the file stays pending and this returns None.
    A message steered into a running turn stays pending, returning None, until a later
    call finds the turn read it or queues it (`_handed`).
    """
    channel = channels.channel(thread)
    with state.admission(channel) as allowed:
        if not allowed:
            return None

        return _deliver_next(mailbox, thread, settler, while_current)


def _deliver_next(
    mailbox: Path,
    thread: str,
    settler: abc.Callable[[], object],
    while_current: abc.Callable[[], ty.ContextManager[bool]],
) -> tuple[Path, str] | None:
    with home.guard.operation(), store.receive_lock(mailbox, wait=False) as held:
        found = store.peek_next(mailbox) if held else None
        if found is None:
            return None

        if not _handed(mailbox, thread, found, settler):
            return None

        with while_current() as current:
            return (store.mark_done(found[0]), found[1]) if current else None
