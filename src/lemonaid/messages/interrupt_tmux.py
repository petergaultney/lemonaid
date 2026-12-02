"""Interrupt a lemon's turn through tmux, with one Escape.

A second Escape on Claude's empty composer opens its rewind menu, so exactly one is sent, and
only while the pane shows a turn running.
"""

from ..front_end import turn_screen
from ..inbox import db
from . import autoresume_tmux


def interrupt(row: db.Notification) -> str:
    """Stop the turn *row*'s lemon is in. Returns why it couldn't, or ""."""
    pane, why = autoresume_tmux.typable(row)
    if why:
        return why

    if not turn_screen.interruptible(autoresume_tmux.screen(row) or ""):
        return f"pane {pane} shows no turn to interrupt"

    return "" if autoresume_tmux.press(row, pane, "Escape") else f"could not type into pane {pane}"
