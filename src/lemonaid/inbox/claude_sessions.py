"""Claude Code's sessions behind inbox rows, and which of them can be resumed."""

from collections import abc

from ..harness.claude import session_socket
from . import db
from .harness_sessions import HarnessSessions


def _missing(row: db.Notification) -> bool:
    session = str(row.metadata.get("session_id") or "")
    return not session or not any(session_socket.claude_dir().glob(f"projects/*/{session}.jsonl"))


def _gone(rows: abc.Sequence[db.Notification]) -> set[str]:
    return {row.channel for row in rows if _missing(row)}


SESSIONS = HarnessSessions("claude", _gone)
