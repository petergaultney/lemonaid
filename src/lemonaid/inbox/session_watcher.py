"""The inbox's side of the transcript watcher: what it reads and records in the database."""

import functools
import sqlite3
import time
import typing as ty
from collections import abc
from pathlib import Path

import lemonaid.bookmark.alive
import lemonaid.harness.openclaw.watcher  # noqa: F401  (sets openclaw.watcher)

from .. import bookmark, config, handlers, status_registry
from ..audit import events
from ..brief import attached
from ..brief import status as brief_status
from ..config import Config
from ..harness import claude, openclaw, opencode
from ..harness.claude import live_sessions
from ..harness.codex import turns
from ..hooks import end_reports
from ..lemon_watchers import start_unified_watcher, tty_processes, watcher
from ..restore import auto, front_ends, loss, readiness
from ..watch import codex_waiter
from . import db, ended, session_snapshot, teardown_evidence

_LOSS_SECONDS = 30.0  # between checks for lemons lost with their terminal server
_READY_SECONDS = 60.0  # between checks of which running lemons a restore would miss


def active_sessions() -> list[session_snapshot.ActiveRow]:
    with db.connect() as conn:
        return session_snapshot.active_sessions(db.get_active(conn))


def mark_channel_read(channel: str) -> int:
    with db.connect() as conn:
        return db.mark_all_read_for_channel(conn, channel)


def mark_channel_unread(channel: str) -> int:
    with db.connect() as conn:
        return db.mark_unread_for_channel(conn, channel)


def mark_channel_read_after_turn(channel: str) -> int:
    with db.connect() as conn:
        return db.mark_read_after_turn(conn, channel)


def record_channel_turn(channel: str, at: float | None) -> None:
    with db.connect() as conn:
        db.record_turn(conn, channel, at)


def update_channel_message(channel: str, message: str) -> int:
    with db.connect() as conn:
        return db.update_message(conn, channel, message)


def protected_brief_channels(brief_status_of: abc.Callable[[Path], str]) -> set[str]:
    """Channels whose attached brief is waiting for a person to act."""
    with db.connect() as conn:
        channels = [
            n.channel
            for n in db.get_active(conn, switch_source=None)
            if not teardown_evidence.applies(n)
        ]
        paths = attached.by_channel(conn, channels)
    yours = status_registry.yours(config.brief_statuses())
    return {channel for channel, path in paths.items() if brief_status_of(path) in yours}


def locate_sessions(active: list[tuple]) -> dict[str, str | ty.Literal[False] | None]:
    """Where each active session that can outlive its tty runs now (see handlers)."""
    channels = {row[0] for row in active if row[7] in handlers.PER_SESSION_SOURCES}
    if not channels:
        return {}

    with db.connect() as conn:
        sessions = [
            (n.switch_source, {**n.metadata, "channel": n.channel})
            for n in db.get_active(conn, switch_source=None)
            if n.channel in channels
        ]
    return handlers.where_sessions_are(sessions)


def record_channel_location(
    channel: str,
    session: str,
    window: str,
    socket: str | None = None,
    session_order: session_snapshot.SessionOrder | None = None,
) -> None:
    """Note where a session is sitting, so `tmux restore` can rebuild it.

    Done on the watcher's poll rather than only when a session notifies:
    an idle session would otherwise never record one, and those are the
    ones whose position is hardest to remember after a crash.
    """
    with db.connect() as conn:
        db.record_location(conn, channel, session, window, socket, session_order)


def record_channel_model(channel: str, provider: str, model: str) -> None:
    with db.connect() as conn:
        db.record_model(conn, channel, provider, model)


def record_channel_context(channel: str, used: int, window: int) -> None:
    with db.connect() as conn:
        db.record_context(conn, channel, used, window)


# The watcher's archive reasons, by the end cause each records.
_CAUSES = {
    "pane-gone": ended.PANE_CLOSED,
    "process-exited": ended.PROCESS_EXITED,
    "no-codex-in-cwd": ended.PROCESS_EXITED,
    "replaced-on-tty": ended.REPLACED,
}


def _brief_done(conn: sqlite3.Connection, channel: str) -> bool:
    path = attached.by_channel(conn, [channel]).get(channel)

    return (
        path is not None
        and path.is_file()
        and brief_status.split(path.read_text()).status == "done"
    )


def sweep_done_crashed(conn: sqlite3.Connection, by: str) -> list[str]:
    """Archive crashed rows whose brief says `done`; returns their channels."""
    swept = [
        row.channel
        for row in loss.candidates(conn)
        if ended.cause(row.metadata) == ended.CRASHED and _brief_done(conn, row.channel)
    ]
    for channel in swept:
        db.archive_channel(
            conn, channel, "crashed with a done brief", cause=ended.PROCESS_EXITED, by=by
        )

    return swept


def _crashed(conn: sqlite3.Connection, row: db.Notification | None, why: str) -> bool:
    """Whether the newest lemon on its tty stopped while its pane lives, without the quit
    report its harness gives (only a harness that reports quits counts). A lemon whose
    brief says `done` finished its work, so there is nothing for restore to bring back."""
    return (
        row is not None
        and not _brief_done(conn, row.channel)
        and why.split(" ", 1)[0] == "process-exited"
        and not ended.reported(row.metadata)
        and not db.newer_on_tty(conn, row)
        and end_reports.reported(row.channel.partition(":")[0], row.metadata.get("cwd") or "")
    )


def archive_channel(channel: str, why: str) -> None:
    """Archive all notifications for a channel whose session exited, and audit it.

    A lemon whose server is gone is marked lost instead, and one whose harness crashed
    is marked crashed. A harness that reported its own end (`exit_reason`) ended by the
    user's hand, whatever the watcher then saw.
    """
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
        gone = loss.gone_with_server(conn, row, by="inbox watcher") if row is not None else ""
        if gone == ended.SERVER_LOST:
            events.record("inbox-lost", channel, row.metadata.get("tty", ""), by="inbox watcher")
            return

        if gone:
            events.record("inbox-archive", channel, why, by="inbox watcher")
            return

        if _crashed(conn, row, why):
            db.mark_crashed(conn, channel, "inbox watcher", why)
            events.record("inbox-crashed", channel, why, by="inbox watcher")
            return

        cause = (row is not None and ended.reported(row.metadata)) or _CAUSES.get(
            why.split(" ", 1)[0], ended.PROCESS_EXITED
        )
        db.archive_channel(conn, channel, why, cause=cause, by="inbox watcher")
    events.record("inbox-archive", channel, why, by="inbox watcher")


def start(
    config: Config,
    brief_status_of: abc.Callable[[Path], str],
    detached_channels: abc.Callable[[set[str]], None],
) -> None:
    last_repair: float | None = None
    last_loss: float | None = None  # the first pass looks for lemons lost before the inbox started
    last_ready: float | None = None  # the first check waits for locations to be recorded
    was_up = True  # whether a terminal to restore into ran at the last loss check
    harness_ttys = tty_processes.Reused(
        lambda args: any(
            watcher.is_harness(args, name) for name in ("claude", "codex", "openclaw", "opencode")
        )
    )

    rows: list[db.Notification] = []

    def active() -> list[tuple]:
        nonlocal rows, last_repair, last_loss, last_ready, was_up
        now = time.monotonic()
        if last_repair is None or now - last_repair >= 10:
            last_repair = now
            locations = handlers.codex_tmux_locations()
            if locations is not None:
                with db.connect() as conn:
                    handlers.repair_tmux_locations(conn, locations)
                    codex_waiter.restore(
                        conn,
                        {
                            thread: {match["tty"] for match in matches}
                            for thread, matches in locations.items()
                        },
                    )
            with db.connect() as conn:
                bookmark.alive.sweep(conn, by="inbox watcher")
        if last_loss is None or now - last_loss >= _LOSS_SECONDS:
            first = last_loss is None
            last_loss = now
            up = any(terminal.up() for terminal in front_ends.restorers())
            came_up, was_up = up and not was_up, up
            with db.connect() as conn:
                newly = loss.mark(conn, by="inbox watcher")
                for row in newly:
                    events.record(
                        "inbox-lost", row.channel, row.metadata.get("tty", ""), by="inbox watcher"
                    )
                turns.settle_stale(conn, time.time())
                for channel in sweep_done_crashed(conn, by="inbox watcher"):
                    events.record(
                        "inbox-archive", channel, "crashed with a done brief", by="inbox watcher"
                    )
                if auto.due(conn, config.restore.auto, bool(newly) or first or came_up):
                    auto.trigger()
        if last_ready is None:
            last_ready = now
        elif now - last_ready >= _READY_SECONDS:
            last_ready = now
            with db.connect() as conn:
                readiness.check(conn, config)
        # The watcher reads all four metadata maps immediately after get_active.
        with db.connect() as conn:
            rows = db.get_active(conn)
        return session_snapshot.active_sessions(rows)

    start_unified_watcher(
        backends=ty.cast(list, [claude.watcher, openclaw.watcher, opencode.watcher]),
        get_active=active,
        mark_read=mark_channel_read,
        update_message=update_channel_message,
        archive_channel=archive_channel,
        mark_unread=mark_channel_unread,
        record_location=record_channel_location,
        record_model=record_channel_model,
        record_context=record_channel_context,
        models=lambda: session_snapshot.recorded_models(rows),
        sockets=lambda: session_snapshot.recorded_sockets(rows),
        session_orders=lambda: session_snapshot.recorded_tmux_session_orders(rows),
        pane_ids=lambda: session_snapshot.recorded_tmux_pane_ids(rows),
        locate_sessions=locate_sessions,
        auto_read_patterns=config.inbox.auto_read,
        mark_read_after_turn=mark_channel_read_after_turn,
        record_turn=record_channel_turn,
        protected_channels=functools.partial(protected_brief_channels, brief_status_of),
        detached_channels=detached_channels,
        tty_processes=lambda fresh: harness_ttys.by_tty(fresh, time.time()),
        claude_sessions=live_sessions.by_tty,
    )
