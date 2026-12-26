"""Session titles that arrive after the inbox first named a session."""

import threading
import time
from collections import abc

from . import claude_titles, codex_titles

_UPGRADES = (claude_titles.upgrade, codex_titles.upgrade)


def upgrade(mtimes: dict[str, float]) -> bool:
    """Give each live session the title its harness now has for it; True if any changed. *mtimes*
    remembers what was read across calls."""
    return any([each(mtimes) for each in _UPGRADES])


_RESCAN_SECONDS = 20


class Scanner:
    """Runs `upgrade` off the event loop, at most every 20 seconds: resolving a title
    reads a transcript, which is too slow to do on every refresh tick.
    """

    def __init__(self) -> None:
        self._mtimes: dict[str, float] = {}
        self._last = 0.0

    def maybe_scan(self, upgraded: abc.Callable[[], None]) -> None:
        """Start a scan if one is due; `upgraded` runs, on the scan's thread, if a name changed."""
        now = time.time()
        if now - self._last < _RESCAN_SECONDS:
            return

        def scan() -> None:
            if upgrade(self._mtimes):
                upgraded()

        self._last = now
        threading.Thread(target=scan, daemon=True).start()
