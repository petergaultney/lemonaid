"""A user's side of the threads in a lemon's brief: what they say is written into the brief, then
sent to the lemon."""

import datetime
from collections import abc
from pathlib import Path

from ..brief import responsible, store, threads, verbs_cli
from . import to_brief

_SETTLE = "`lemonaid brief settle --self {number}`"


def how(number: int) -> str:
    return (
        "Your user reads your reply in your brief. Before you end your turn, write it there with"
        f" `lemonaid brief reply --self {number} -`, which reads Markdown from stdin. If it needs"
        f" no reply, run {_SETTLE.format(number=number)}."
    )


def _edited(path: Path, change: abc.Callable[[str], str]) -> str:
    try:
        return verbs_cli.edit(path, change, preserve_existing=True)
    except OSError as cause:
        return str(cause)


def _sent(path: Path, body: str) -> str:
    try:
        to_brief.send(path, body)
    except (OSError, ValueError, store.ChangedUnderneath) as cause:
        return str(cause)

    return ""


def _told(path: Path, body: str, done: str) -> str:
    why = _sent(path, body)
    return f"{done}, but the lemon wasn't told: {why}" if why else ""


def added(path: Path, said: str) -> tuple[int, str]:
    """A thread its user starts with *said*: its number, and "" or why it wasn't written.

    The lemon isn't told."""
    numbers = [0]

    def change(text: str) -> str:
        after, numbers[0] = threads.started(
            text, threads.shown(said), responsible.default()[0], datetime.datetime.now()
        )
        return after

    error = _edited(path, change)
    return numbers[0], error


def start(path: Path, said: str) -> str:
    """Start a thread with the lemon of the brief at *path*; "" once it is written and sent."""
    number, error = added(path, said)
    if error:
        return error

    body = f"T{number}, a thread from your brief view: {said.strip()}\n\n{how(number)}"
    return _told(path, body, "The thread is in the brief")


def reply(path: Path, number: int, question: str, said: str) -> str:
    """Reply in thread *number*, whose title is *question*; "" once it is written and sent."""

    def change(text: str) -> str:
        threads.found(text, number, question)
        return threads.replied(
            text,
            number,
            threads.shown(said),
            responsible.default()[0],
            datetime.datetime.now(),
        )

    if error := _edited(path, change):
        return error

    body = f"T{number}, your user replied in your brief: {said.strip()}\n\n{how(number)}"
    return _told(path, body, "The reply is in the brief")


def fold(path: Path, number: int, question: str, collapsed: bool) -> str:
    """Collapse or open a thread; "" once done, else why not."""
    return _edited(path, lambda text: threads.folded(text, number, question, collapsed))


def delete(path: Path, number: int, question: str) -> str:
    """Remove a thread, telling the lemon if it still owed a reply or waited for one; "" once done."""
    open_before: list[bool] = []

    def change(text: str) -> str:
        entry = threads.found(text, number, question)
        open_before[:] = [entry.waiting or entry.asks]
        return threads.deleted(text, number, question)

    if error := _edited(path, change):
        return error

    if not open_before[0]:
        return ""

    return _told(
        path,
        f"T{number} is withdrawn, so do nothing more on it: {question}",
        f"T{number} is deleted",
    )
