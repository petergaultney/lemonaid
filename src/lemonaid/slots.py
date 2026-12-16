"""Loops of one process that take turns doing their work.

Hundreds of threads reading files and the database together spend several times the CPU the
same reads cost one after another, so the scout host lets a few of its loops check at once.
"""

import contextlib
import threading
from collections import abc

_here = threading.local()  # .inside: the Slots this thread is in; .held: whether it has one


class Slots:
    """At most *count* threads are inside `with slots:` at once.

    A thread that has waited *patience* seconds goes ahead without a slot, so one stuck on a
    slow disk delays the others but never stops them.
    """

    def __init__(self, count: int, patience: float = 30.0):
        self._free = threading.Semaphore(count)
        self._patience = patience

    def __enter__(self) -> None:
        _here.held = self._free.acquire(timeout=self._patience)
        _here.inside = self

    def __exit__(self, *_: object) -> None:
        if _here.held:
            self._free.release()
        _here.inside = None


@contextlib.contextmanager
def yielded() -> abc.Iterator[None]:
    """Give this thread's slot to others while it sleeps or waits; nothing outside a slot."""
    inside: Slots | None = getattr(_here, "inside", None)
    if inside is None:
        yield
        return

    inside.__exit__()
    try:
        yield
    finally:
        inside.__enter__()
