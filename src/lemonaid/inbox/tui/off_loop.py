"""Database work begun by a key, run where a locked database can't hold up the screen."""

import sqlite3
import typing as ty
from collections import abc

from textual.app import App

from ...log import get_logger

_log = get_logger("tui")
T = ty.TypeVar("T")


def run(
    app: App,
    work: abc.Callable[[], T],
    done: abc.Callable[[T], None],
    failed: abc.Callable[[str], None],
) -> None:
    """*done* gets what *work* returns, back on the event loop, or *failed* why it couldn't."""

    def attempt() -> None:
        try:
            result = work()
        except sqlite3.OperationalError as error:
            _log.warning("a change from the screen failed: %s", error)
            app.call_from_thread(failed, f"nothing changed: {error}")
            return

        app.call_from_thread(done, result)

    app.run_worker(attempt, thread=True, group="off-loop")
