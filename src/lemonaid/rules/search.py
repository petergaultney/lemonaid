"""Regex searches with a time limit, which Python's `re` doesn't have.

A SIGALRM timer interrupts a search, because `re` checks for signals while it backtracks.
Signals reach only the main thread, where the Stop hook and `lemonaid rules` run.
"""

import contextlib
import re
import signal
import typing as ty
from collections import abc


class TooSlow(Exception):
    pass


def _expire(signum: int, frame: ty.Any) -> None:
    raise TooSlow


@contextlib.contextmanager
def limit(seconds: float) -> abc.Iterator[None]:
    """Raises TooSlow in the block once *seconds* have passed, and at once when none are
    left. Blocks under it can't nest: the inner one's end cancels the outer timer."""
    if seconds <= 0:
        raise TooSlow

    previous = signal.signal(signal.SIGALRM, _expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def search(regex: str, text: str, seconds: float) -> re.Match[str] | None:
    """Raises TooSlow when compiling and searching take longer than *seconds*."""
    with limit(seconds):
        return re.search(regex, text)


def in_any(regex: str, texts: abc.Iterable[str], seconds: float) -> bool:
    """Whether *regex* is found in one of *texts*; raises TooSlow when compiling and every
    search take longer than *seconds* together."""
    with limit(seconds):
        compiled = re.compile(regex)
        return any(compiled.search(text) for text in texts)
