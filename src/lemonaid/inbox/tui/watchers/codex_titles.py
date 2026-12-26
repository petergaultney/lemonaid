"""The titles Codex gives its threads."""

from ....harness.codex import threads
from ....log import get_logger
from ... import db, session_title

_log = get_logger("tui")


def upgrade(mtimes: dict[str, float]) -> bool:
    """Give each live Codex session the title Codex has for its thread; True if any changed.

    Codex hook payloads carry no title, so the inbox starts with the cwd's name.
    """
    with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
        rows = [
            # a reconciled row can sit on a transient channel; session_id is the thread
            (n.id, n.channel, n.metadata.get("session_id") or n.channel.removeprefix("codex:"))
            for n in db.get_active(conn, switch_source=None)
            if n.channel.startswith("codex:") and n.metadata.get("name_source") != "codex_title"
        ]
    records = threads.get(thread for _, _, thread in rows)

    upgraded = False
    with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
        for notification_id, channel, thread in rows:
            record = records.get(thread)
            if record is None or not record.name:
                continue

            name = session_title.canonical(conn, channel, record.name)
            if db.refresh_auto_name(conn, notification_id, name, "codex_index"):
                upgraded = True
                _log.info("name upgraded: %d -> %r (codex_index)", notification_id, name)

    return upgraded
