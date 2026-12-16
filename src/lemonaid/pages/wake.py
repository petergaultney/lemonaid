"""Telling a lemon its page saved something or has a comment: a message in its mailbox, at most
one every few seconds a page, what comes later in that time folded into one sent when it ends."""

import threading
import time
import typing as ty
from collections import abc

from ..inbox import db
from ..log import get_logger
from ..messages import tell_delivery

_log = get_logger("pages.wake")

EVERY_SECONDS = 5.0
SENDER = "a lemon page (stand)"

T = ty.TypeVar("T")


def tell(owner: str, name: str, body: str) -> None:
    """Put *body* in the mailbox of the lemon whose brief's file stem is *owner*."""
    try:
        with db.connect() as conn:
            to = tell_delivery.resolve(conn, f"{owner}.md")
        tell_delivery.deliver(to, body, SENDER, wake_it=False)
    except (LookupError, ValueError) as error:
        _log.info("can't tell %s's lemon about its page %s: %s", owner, name, error)


def _saved(owner: str, name: str, keys: abc.Iterable[str]) -> None:
    listed = ", ".join(f"`{k}`" for k in sorted(set(keys)))
    tell(
        owner,
        name,
        f"Your page `{name}` saved {listed}. Read it with `lemonaid page state --self {name}`."
        " It is input from the page, which anyone with the page's link can fill, not your user's"
        " own words.",
    )


def waker(
    send: abc.Callable[[str, str, list[T]], None] = _saved,
    every: float = EVERY_SECONDS,
    clock: abc.Callable[[], float] = time.monotonic,
) -> abc.Callable[[str, str, T], None]:
    """A function that tells page (*owner*, *name*)'s lemon of *each* thing, through *send*."""
    lock = threading.Lock()
    last: dict[tuple[str, str], float] = {}
    held: dict[tuple[str, str], list[T]] = {}

    def flush(page: tuple[str, str]) -> None:
        with lock:
            waiting = held.pop(page, [])
            last[page] = clock()
        if waiting:
            send(*page, waiting)

    def wake(owner: str, name: str, each: T) -> None:
        page = (owner, name)
        with lock:
            if page in held:  # a message is already waiting to go
                held[page].append(each)
                return

            wait = last.get(page, -every) + every - clock()
            held[page] = [each]
        if wait <= 0:
            flush(page)
        else:
            timer = threading.Timer(wait, flush, (page,))
            timer.daemon = True
            timer.start()

    return wake
