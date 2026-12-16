"""`lemonaid bootstrap --undo`: stop the two lemons and reverse what bootstrap recorded."""

import subprocess
from collections import abc

from ....config import load_config
from ....inbox import db
from ....launch.end import coordinator, plan
from . import changes, pair, starting

_ANY_STATUS = ("none", "blocked", "alert", "running", "outside", "merge", "approve", "done")


def _stop(starter: pair.Starter) -> tuple[bool, str]:
    """Whether the starter's lemon is stopped now, and the line to print."""
    found = starting.latest(starter)
    if found and found.silent_window:
        return False, starting.silent_advice(starter, found)

    if found is None or not found.running:
        return True, f"{starter.title}: not running"

    try:
        with db.connect() as conn:
            planned = plan.build(
                conn, found.lemon_id, load_config(), _ANY_STATUS, orphan_children=True
            )
        coordinator.run(planned)
    except (LookupError, ValueError, OSError, TimeoutError, subprocess.SubprocessError) as why:
        return False, f"{starter.title}: still running: {why}"

    return True, f"{starter.title}: stopped"


def run() -> abc.Iterator[str]:
    """The lines to print. Sessions, folders and skills stay, and ended lemons' briefs are archived."""
    stopped, lines = zip(*[_stop(starter) for starter in (pair.SETUP, pair.HQ)], strict=True)
    yield from lines
    if not all(stopped):
        yield "Nothing else was changed. Run `lemonaid bootstrap --undo` again once both have stopped."
        return

    yield from changes.reverse()
    yield "Your tmux sessions and folders are still there. Both briefs are kept for the next bootstrap."
