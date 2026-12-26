"""Codex's threads behind inbox rows, and which of them can be resumed."""

from collections import abc

from ..harness.codex import channels, threads
from . import db
from .harness_sessions import HarnessSessions


def _gone(rows: abc.Sequence[db.Notification]) -> set[str]:
    """Codex answers for all the rows at once."""
    asked = {row.channel: channels.thread(row.channel) for row in rows}
    gone = threads.gone(asked.values())
    return {channel for channel, thread in asked.items() if thread in gone}


SESSIONS = HarnessSessions("codex", _gone)
