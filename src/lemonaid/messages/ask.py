"""A user's questions to a lemon, made in a view of its brief: each is written into the brief, then
sent, and later collapsed or deleted there."""

import datetime
from collections import abc
from pathlib import Path

from ..brief import qa, store, verbs_cli
from . import to_brief


def _message(number: int, question: str) -> str:
    return (
        f"Q{number}, asked from your brief view: {question.strip()}\n\n"
        "Your user reads the answer in your brief. Before you end your turn, write it there with"
        f" `lemonaid brief answer --self {number} -`, which reads Markdown from stdin."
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


def ask(path: Path, question: str) -> str:
    """Ask the lemon of the brief at *path*; "" when the question is in the brief and sent."""
    numbers: list[int] = []

    def change(text: str) -> str:
        after, number = qa.asked(text, question, datetime.datetime.now())
        numbers[:] = [number]
        return after

    if error := _edited(path, change):
        return error

    why = _sent(path, _message(numbers[0], question))
    return f"The question is in the brief, but the lemon wasn't told: {why}" if why else ""


def fold(path: Path, number: int, question: str, collapsed: bool) -> str:
    """Collapse or open an answer; "" once done, else why not."""
    return _edited(path, lambda text: qa.folded(text, number, question, collapsed))


def delete(path: Path, number: int, question: str) -> str:
    """Remove a question and its answer, telling the lemon if it still owed one; "" once done."""
    owed: list[bool] = []

    def change(text: str) -> str:
        owed[:] = [any(entry.number == number for entry in qa.unanswered(text))]
        return qa.deleted(text, number, question)

    if error := _edited(path, change):
        return error

    if not owed[0]:
        return ""

    why = _sent(path, f"Q{number} is withdrawn, so don't answer it: {question}")
    return f"Q{number} is deleted, but the lemon wasn't told: {why}" if why else ""
