"""The titles Claude Code gives its sessions as their conversations go on."""

from ....harness.claude import notify
from ....log import get_logger
from ... import db, session_title

_log = get_logger("tui")


def upgrade(mtimes: dict[str, float]) -> bool:
    """Give each live Claude session the title its transcript now has; True if any changed.

    Claude names a session only once it has some content, so the name in the
    inbox starts as a tmux/cwd placeholder, and a long-running session's hooks
    alone would leave it there. *mtimes* remembers each transcript's
    modification time across calls, so an unchanged one is not read again.
    """
    with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
        candidates = [
            (
                n.id,
                n.channel,
                n.metadata.get("session_id", ""),
                n.metadata.get("cwd", ""),
                n.metadata.get("transcript_path"),
            )
            for n in db.get_active(conn, switch_source=None)
            if n.channel.startswith("claude:")
            and n.metadata.get("name_source") not in ("claude_rename", "claude_index")
            and n.metadata.get("session_id")
            and n.metadata.get("cwd")
        ]

    upgraded = False
    for notification_id, channel, session_id, cwd, transcript_path in candidates:
        transcript = notify.find_transcript(session_id, cwd, transcript_path)
        if not transcript:
            continue

        # resolve_session_name reads the full transcript, which can be
        # megabytes. With 60+ sessions this dominates CPU when nothing
        # has changed.
        cache_key = str(transcript)
        try:
            mtime = transcript.stat().st_mtime
        except OSError:
            continue

        if mtime == mtimes.get(cache_key):
            continue

        mtimes[cache_key] = mtime
        resolved = notify.resolve_session_name(session_id, cwd, transcript_path)
        if not resolved:
            continue

        with db.connect(timeout=db.UI_TIMEOUT_SECONDS) as conn:
            name = session_title.canonical(conn, channel, resolved.name)
            if db.refresh_auto_name(conn, notification_id, name, resolved.source):
                upgraded = True
                _log.info(
                    "name upgraded: %d -> %r (%s)",
                    notification_id,
                    name,
                    resolved.source,
                )

    return upgraded
