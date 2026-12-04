"""Bring back, through cmux, a lemon whose harness exited.

lemonaid has no way to type into a cmux surface, so an idle cmux lemon with
no waiter can't be prompted, only told about.
"""

import shlex
from pathlib import Path

from ..config import Config
from ..front_end.cmux import navigation
from ..inbox import db
from ..restore import launch
from . import wake


def start(row: db.Notification, config: Config, text: str = wake.PROMPT, held: str = "") -> str:
    """Resume *row*'s session on *text* in a new, unfocused workspace. Returns why not, or "".

    *held* is always "": lemonaid recreates no cmux workspace before a start.
    """
    planned = launch.launch(row, config, "")
    if planned is None:
        return "no working directory or resume command is recorded for it"
    if why := launch.preload(planned):
        return why

    # With no prompt, the line carries only the flags that keep a Codex's startup
    # dialogs from stopping it; the prompt is one more word for cmux to quote.
    words = [*shlex.split(planned.line), text]
    if not navigation.open_workspace(
        planned.cwd, words, row.name or Path(planned.cwd).name, focus=False
    ):
        return "cmux could not open a workspace for it"

    return ""
