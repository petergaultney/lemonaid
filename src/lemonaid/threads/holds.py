"""What the Stop hook sends a lemon back with while it owes its user a reply, and how many times it
has in one turn.

The hook runs once per attempt to end a turn, so the count is a file per session.
"""

import os
import re
import textwrap
from pathlib import Path

from ..watch import cursors
from . import reading

LIMIT = 5  # what a lemon that can't write its brief may spend before its turn ends anyway

_UNANSWERED = (
    "Your user said this in a thread in {brief}, and it has no reply yet:\n{questions}\n"
    "Write each reply with `lemonaid brief reply --self <number> -` (Markdown on stdin), then end"
    " your turn. If you can't answer yet, write what you know and what you are waiting for. If one"
    ' needs no reply, run `lemonaid brief settle --self <number> "<why>"` instead.'
)


def _file(session_id: str) -> Path:
    state = Path(os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid").expanduser()
    return state / "thread-holds" / ("session-" + re.sub(r"[^\w.-]", "_", session_id))


def count(session_id: str) -> int:
    try:
        return int(_file(session_id).read_text())
    except (FileNotFoundError, ValueError):
        return 0


def add(session_id: str) -> None:
    cursors.write_text(_file(session_id), str(count(session_id) + 1))


def clear(session_id: str) -> None:
    _file(session_id).unlink(missing_ok=True)


def owed(name: str, text: str) -> str:
    """What to tell the lemon of the brief *name* to answer before its turn ends, or ""."""
    waiting = reading.unanswered(text)
    if not waiting:
        return ""

    listed = "\n".join(
        textwrap.indent(f"- T{entry.number}: {entry.turns[-1].text}", "  ").removeprefix("  ")
        for entry in waiting
    )
    return _UNANSWERED.format(brief=name, questions=listed)
