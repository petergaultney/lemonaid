"""Delivery adapters: how a waiter hands one event to the lemon it wakes.

Event detection (doc_events.py) never knows which harness it is waking. Each adapter takes
the event message and either delivers it or raises `Failed`; a waiter records an event as
reported only after its delivery succeeds.
"""

import typing as ty
from collections import abc

# A delivery may return a wait to run with the mailbox unlocked, before its mail is claimed.
Deliver = ty.Callable[[str], abc.Callable[[], None] | None]


class Failed(Exception):
    pass


class Labeled(str):
    """An event message with the few words its source gives for a one-line summary of the batch,
    how many events it holds, whether any is a comment, and whether it holds mailbox mail."""

    label: str
    events: int
    comments: bool
    mail: bool

    def __new__(
        cls,
        message: str,
        label: str,
        events: int = 1,
        comments: bool = False,
        mail: bool = False,
    ) -> "Labeled":
        found = super().__new__(cls, message)
        found.label, found.events, found.comments, found.mail = label, events, comments, mail
        return found


def label_of(message: str) -> str:
    return message.label if isinstance(message, Labeled) else ""


def events_in(message: str) -> int:
    return message.events if isinstance(message, Labeled) else 1


def has_comments(message: str) -> bool:
    return message.comments if isinstance(message, Labeled) else False


def has_mail(message: str) -> bool:
    return message.mail if isinstance(message, Labeled) else False


def to_stdout(message: str) -> None:
    print(message, flush=True)
