"""Claude and Codex session titles that arrive after the inbox first named a session."""

import threading
import time
from collections import abc

from ....harness.claude import notify
from ....harness.codex import threads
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

    return _upgrade_codex() or upgraded


def _upgrade_codex() -> bool:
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


_RESCAN_SECONDS = 20


class Scanner:
    """Runs `upgrade` off the event loop, at most every 20 seconds: resolving a title
    reads a transcript, which is too slow to do on every refresh tick.
    """

    def __init__(self) -> None:
        self._mtimes: dict[str, float] = {}
        self._last = 0.0

    def maybe_scan(self, upgraded: abc.Callable[[], None]) -> None:
        """Start a scan if one is due; `upgraded` runs, on the scan's thread, if a name changed."""
        now = time.time()
        if now - self._last < _RESCAN_SECONDS:
            return

        def scan() -> None:
            if upgrade(self._mtimes):
                upgraded()

        self._last = now
        threading.Thread(target=scan, daemon=True).start()
