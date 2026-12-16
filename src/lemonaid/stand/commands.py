"""The commands a lemon's page offers as you type `/`, from its harness on this machine.

Asking a harness takes from a fraction of a second (Claude, the gateway) to a few (Codex's app
server), so each answer is kept a few minutes for every lemon that would get the same one.
"""

import threading
import time
from pathlib import Path

from .. import slash
from ..front_end import location, pick, reach
from ..harness.openclaw import sessions
from ..inbox import db

KEEP_SECONDS = 300.0
_TIMEOUT = 20.0

# Claude commands whose answer Claude Code prints in its terminal and doesn't record in the
# conversation the page reads.
CLAUDE_NOTES = {
    name: "shows only in the terminal"
    for name in ("context", "usage", "insights", "heapdump", "skill-doctor", "list-agents")
}

_kept: dict[tuple[str, str], tuple[float, list[slash.entry.Command]]] = {}
_lock = threading.Lock()


def _keyed(row: db.Notification) -> tuple[str, str]:
    """What the lemon's commands are kept by: lemons of one harness in one directory get the same."""
    if row.channel.startswith(sessions.PREFIX):
        return "openclaw", sessions.session_key(row.channel)

    return row.channel.split(":", 1)[0], str(row.metadata.get("cwd") or Path.home())


def _asked(harness: str, at: str) -> list[slash.entry.Command]:
    """Raises OSError when the harness can't say, or lemonaid can't ask it."""
    if harness == "openclaw":
        return slash.openclaw.read(at, sessions.cli(), _TIMEOUT)

    if harness == "claude":
        return slash.claude.read(Path(at), CLAUDE_NOTES, _TIMEOUT)

    if harness == "codex":
        return slash.codex.read(Path(at), _TIMEOUT)

    raise OSError(f"lemonaid can't list {harness}'s commands")


def of(channel: str) -> dict:
    """{commands, problem}: the commands the lemon on *channel* takes, each as `Command` fields."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return {"commands": [], "problem": f"No live lemon on {channel}"}

    if reach.why_not(row, pick.named(location.of(row.metadata, row.switch_source).front_end)):
        return {"commands": [], "problem": ""}

    key, now = _keyed(row), time.monotonic()
    with _lock:
        kept = _kept.get(key)
    if kept and now - kept[0] < KEEP_SECONDS:
        found = kept[1]
    else:
        try:
            found = _asked(*key)
        except OSError as error:
            return {"commands": [], "problem": str(error)}

        with _lock:
            _kept[key] = (now, found)
    return {"commands": [each._asdict() for each in found], "problem": ""}
