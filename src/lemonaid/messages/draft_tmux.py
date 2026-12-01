"""Read and clear text left typed, unsent, in a lemon's composer through tmux.

Claude's composer ignores Ctrl-U and a single Escape, so a draft is cleared with backspaces
from the end of its line. A draft over several lines takes a round for each line the cursor
isn't on the last of, and the pane is read again before every round, so a dialog that opens
meanwhile is never typed into.
"""

import time

from ..front_end import composer
from ..inbox import db
from ..launch import window
from . import autoresume_tmux

_ROUNDS = 6
_SPARE_BACKSPACES = 8  # beyond the draft's length; an empty composer ignores them
_SETTLE_SECONDS = 0.3  # for the composer to redraw after the keys


def _draft(screen: str) -> str | None:
    return None if window.dialog_in(screen) else composer.draft(screen)


def shown(row: db.Notification) -> str | None:
    """The draft *row*'s pane shows, "" when its composer is empty, or None when its pane can't
    be found or shows no composer lemonaid can read."""
    screen = autoresume_tmux.screen(row)
    return None if screen is None else _draft(screen)


def clear(row: db.Notification) -> str:
    """Empty *row*'s composer. Returns why it couldn't, or ""."""
    pane, why = autoresume_tmux.typable(row)
    if why:
        return why

    for _ in range(_ROUNDS):
        screen = autoresume_tmux.screen(row) or ""
        if autoresume_tmux.ready_for_input(screen):
            return ""

        typed = _draft(screen)
        if not typed:
            return f"pane {pane} shows no draft lemonaid can read, so it won't type into it"

        count = str(len(typed) + _SPARE_BACKSPACES)
        if not (
            autoresume_tmux.press(row, pane, "End")
            and autoresume_tmux.press(row, pane, "-N", count, "BSpace")
        ):
            return f"could not type into pane {pane}"

        time.sleep(_SETTLE_SECONDS)
    return f"pane {pane} still shows a draft"
