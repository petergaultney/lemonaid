"""Hand a mailbox message to a Codex thread, leaving it pending until Codex accepts it.

Urgent mail goes through `codex_urgent`, which may steer it into a running turn instead.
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
from ..harness.codex import channels, processes
from ..inbox import db
from ..inbox.channel import full_channel_id
from ..launch.restart import state
from . import codex_urgent, receipts, steered, store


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


def queue(thread: str, text: str) -> None:
    """Hand *text* to Codex's queue for *thread*. Raises RuntimeError."""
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


def _hand_over(
    thread: str, path: Path, message: str, urgent: bool, settler: abc.Callable[[], None]
) -> None:
    text = f"lemonaid message: {message.rstrip()}"
    try:
        if urgent:
            codex_urgent.deliver(
                thread,
                text,
                (receipts.message_id(path),),
                lambda each: queue(thread, each),
                settler,
            )
        else:
            queue(thread, text)
    except RuntimeError as error:
        raise RuntimeError(f"{error}\n{path.name} stays pending") from error


def _send(
    mailbox: Path, thread: str, found: tuple[Path, str], settler: abc.Callable[[], None]
) -> None:
    """Hand *found* to *thread*, the thread's first message of a day ending with
    `daily_date`'s line."""
    now, seen = dt.datetime.now(), daily_date.seen_path(full_channel_id("codex", thread))
    day_starts = load_config().inbox.day_starts
    date_line = daily_date.due(seen, now, day_starts)
    message = _with_status_note(mailbox, found[1])
    _hand_over(
        thread,
        found[0],
        f"{message.rstrip()}\n\n{date_line}" if date_line else message,
        store.urgent(found[1]),
        settler,
    )
    if date_line:
        daily_date.mark(seen, now, day_starts)


def deliver_next(
    mailbox: Path,
    thread: str,
    settler: abc.Callable[[], None],
    while_current: abc.Callable[[], ty.ContextManager[bool]] = lambda: contextlib.nullcontext(True),
) -> tuple[Path, str] | None:
    """Queue the oldest pending message into `thread`, then move it to done/.

    Raises `RuntimeError` with the file still pending if `codex queue` fails.
    Returns None while another receiver holds the mailbox, so each message is
    handed out once. A process killed after Codex accepts the message but before the
    move delivers it again on the next watch. So does a recipient that stopped
    being current while the queue ran: the move happens inside `while_current`,
    only if it yields True, and otherwise the file stays pending and this returns None.
    A message already handed to a steer (`steered.handed`) is only moved, never sent
    again. *settler* is `codex_urgent.deliver`'s.
    """
    channel = channels.channel(thread)
    with state.admission(channel) as allowed:
        if not allowed:
            return None

        return _deliver_next(mailbox, thread, settler, while_current)


def _deliver_next(
    mailbox: Path,
    thread: str,
    settler: abc.Callable[[], None],
    while_current: abc.Callable[[], ty.ContextManager[bool]],
) -> tuple[Path, str] | None:
    with home.guard.operation(), store.receive_lock(mailbox, wait=False) as held:
        found = store.peek_next(mailbox) if held else None
        if found is None:
            return None

        if not steered.handed(receipts.message_id(found[0])):
            _send(mailbox, thread, found, settler)
        with while_current() as current:
            return (store.mark_done(found[0]), found[1]) if current else None
