"""How a Codex lemon reads its mailbox."""

import time

from ...inbox import db
from ..mail import Mail
from . import channels, daemon_setup, processes, queued, turns


def unrun() -> dict[str, str]:
    """Why each Codex lemon will not read what Codex holds in its queue, by channel.

    Only a thread that a Codex process has open counts. No process runs one that none
    has open, so it is `dead`, and resuming it starts its turns.
    """
    now = time.time()
    held = queued.held(daemon_setup.codex_home())
    with db.connect() as conn:
        rows = {
            thread: row
            for thread in held
            if (row := db.get_by_channel(conn, channels.channel(thread), unread_only=False))
        }
    reasons = {
        row.channel: reason
        for thread, row in rows.items()
        if (reason := queued.unrun(held[thread], turns.last_end(row), now))
    }
    open_threads = processes.open_threads() if reasons else None
    if not open_threads:
        return {}

    return {
        rows[thread].channel: reasons[rows[thread].channel]
        for thread in rows
        if rows[thread].channel in reasons and thread in open_threads
    }


MAIL = Mail(
    mid_turn="the delivery service queues messages into its Codex thread",
    unarmed="it is idle with no mailbox waiter to start a turn from queued messages",
    held=unrun,
    recovery=(
        "To make it read its messages, see docs/recovery.md, under "
        '"A Codex lemon whose messages Codex holds".'
    ),
)
