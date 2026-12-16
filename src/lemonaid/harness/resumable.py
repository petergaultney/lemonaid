"""Whether a lemon's conversation still exists, so a restart could resume it."""

from ..inbox import db, unreachable
from .openclaw import agent_gone, sessions


def of(row: db.Notification) -> bool:
    if row.channel.startswith(sessions.PREFIX):
        return agent_gone.resumable(row)

    return not unreachable.reason(row)
