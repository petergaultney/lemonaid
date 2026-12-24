"""How many times in one turn the Stop hook has sent a lemon back to answer its user's questions.

The hook runs once per attempt to end a turn, so the count is a file per session.
"""

import os
import re
from pathlib import Path

from ..watch import cursors

LIMIT = 5  # what a lemon that can't write its brief may spend before its turn ends anyway


def _file(session_id: str) -> Path:
    state = Path(os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid").expanduser()
    return state / "question-holds" / ("session-" + re.sub(r"[^\w.-]", "_", session_id))


def count(session_id: str) -> int:
    try:
        return int(_file(session_id).read_text())
    except (FileNotFoundError, ValueError):
        return 0


def add(session_id: str) -> None:
    cursors.write_text(_file(session_id), str(count(session_id) + 1))


def clear(session_id: str) -> None:
    _file(session_id).unlink(missing_ok=True)
