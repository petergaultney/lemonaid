"""Move a Claude lemon's brief to the session that `/clear` starts."""

import time

from ..brief.handoff import clear as handoff_clear
from ..inbox import db
from ..inbox.channel import channel_id
from ..lemon_watchers import get_tty
from ..log import get_logger

_log = get_logger("hooks.claude_start")

# `lemonaid claude session-start` registers the new session's row; Claude runs it beside this hook.
_ROW_WAIT_SECONDS = 3


def carry_across_clear(data: dict) -> str:
    """The channel that `/clear` ended, once its brief belongs to the session in *data*; else ""."""
    session_id = data.get("session_id")
    if not session_id or data.get("source") != "clear":
        return ""

    tty = get_tty()
    if not tty:
        return ""

    channel = channel_id("claude", session_id)
    with db.connect() as conn:
        found = handoff_clear.cleared(conn, channel, tty, time.time())
        if found is None:
            return ""

        source, path, cleared_at = found
        deadline = time.monotonic() + _ROW_WAIT_SECONDS
        while (
            db.get_by_channel(conn, channel, unread_only=False) is None
            and time.monotonic() < deadline
        ):
            time.sleep(0.1)
        if not handoff_clear.carry(conn, source, path, channel, tty, cleared_at):
            _log.warning("kept %s on %s after /clear; %s took no brief", path, source, channel)
            return ""

    _log.info("moved %s from %s to %s after /clear", path, source, channel)
    return source
