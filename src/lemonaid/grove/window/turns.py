"""Which of several overlapping jumps may still switch the terminal and hide the window: the newest."""

import contextlib
import threading
from collections import abc


class Superseded(Exception):
    pass


class Turns:
    def __init__(self) -> None:
        self._newest: object = None
        self._acting = threading.Lock()

    def take(self) -> object:
        self._newest = turn = object()
        return turn

    @contextlib.contextmanager
    def acting(self, turn: object) -> abc.Iterator[None]:
        """Raises Superseded once a newer turn is taken. One turn acts at a time, so a newer one
        taken during this block acts after it and has the last word."""
        with self._acting:
            if self._newest is not turn:
                raise Superseded

            yield
