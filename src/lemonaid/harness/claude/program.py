"""Claude Code's processes, and the sessions they run."""

from pathlib import Path

from ...inbox.channel import channel_id
from ..program import Program
from . import live_sessions


def runs(executable: str) -> bool:
    """Claude Code may name itself by its version number."""
    name = Path(executable).name
    return name == "claude" or (name.replace(".", "").isdigit() and "." in name)


def _channel(session_id: str | None) -> str:
    return channel_id("claude", session_id)


def _ttys() -> dict[str, set[str]] | None:
    by_tty = live_sessions.by_tty()
    if by_tty is None:
        return None

    found: dict[str, set[str]] = {}
    for tty, sessions in by_tty.items():
        for session in sessions:
            found.setdefault(session, set()).add(tty)
    return found


def _holds(session: str, tty: str) -> bool | None:
    return live_sessions.holds(session, tty)


PROGRAM = Program(
    "claude",
    _channel,
    "CLAUDE_CODE_SESSION_ID",
    runs,
    runs,
    ttys=_ttys,
    holds=_holds,
)
