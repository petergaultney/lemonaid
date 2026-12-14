"""Press keys in a lemon's pane through tmux, one at a time, so a dialog redraws between them."""

import time
from collections import abc

from ..front_end import interface
from ..inbox import db
from . import autoresume_tmux

_PAUSE_SECONDS = 0.3


def press(row: db.Notification, presses: abc.Sequence[interface.Press]) -> str:
    pane, why = autoresume_tmux.typable(row)
    if why:
        return why

    for each in presses:
        sent = (
            autoresume_tmux.type_text(row, pane, each.keys)
            if each.text
            else autoresume_tmux.press(row, pane, each.keys)
        )
        if not sent:
            return f"could not type into pane {pane}"

        time.sleep(_PAUSE_SECONDS)
    return ""
