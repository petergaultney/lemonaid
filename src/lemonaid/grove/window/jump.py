"""Jumping from the grove window to the lemon chosen there."""

import sqlite3
import subprocess
from collections import abc
from contextlib import AbstractContextManager

from ... import go, handlers
from ...config import Config
from ...inbox import db, ended
from ...log import get_logger

_log = get_logger("grove.window")
_LOCKED_AFTER_SECONDS = 0.1


def _pane_gone(found: db.Notification) -> bool:
    """Whether the tmux pane the lemon ran in is known to be gone, which resuming it replaces;
    a pane that can't be checked isn't."""
    tty = found.metadata.get("tty")
    return (
        not tty
        or handlers.check_pane_exists_by_tty(
            tty, "tmux", found.metadata.get("tmux_socket"), found.created_at
        )
        is False
    )


def _switch(
    found: db.Notification,
    client: str,
    acting: abc.Callable[[], AbstractContextManager[None]],
    step: abc.Callable[[str], None],
) -> str:
    """Switch *client* to the tmux pane *found* records, once tmux says it is still there."""
    problem = go.jump_problems([found]).get(found.channel, "")
    step("pane checked")
    if not problem:
        with acting():
            go.jump_tmux(found, client)
        step("client switched")
    return problem


def _switched_from_memory(
    known: db.Notification | None,
    client: str,
    acting: abc.Callable[[], AbstractContextManager[None]],
    step: abc.Callable[[str], None],
) -> bool:
    if known is None or known.switch_source != "tmux" or ended.revivable(known.metadata):
        return False

    try:
        problem = _switch(known, client, acting, step)
    except (LookupError, OSError, subprocess.SubprocessError) as error:
        problem = str(error)
    if problem:
        _log.info("waiting for the database about %s: %s", known.channel, problem)
    return not problem


def _locked(error: sqlite3.Error) -> bool:
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF  # the low byte, shared by extended codes
    return code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


def _row(channel: str, timeout: float) -> db.Notification | None:
    with db.connect(timeout=timeout) as conn:
        return db.get_by_channel(conn, channel, unread_only=False)


def to(
    channel: str,
    client: str,
    config: Config,
    known: db.Notification | None,
    acting: abc.Callable[[], AbstractContextManager[None]],
    step: abc.Callable[[str], None],
) -> str:
    """Bring the lemon on *channel* to the front; returns why it couldn't, or "". A tmux lemon
    the terminal grove could jump to switches tmux *client*, the one the window was summoned over;
    one whose pane is gone is resumed by its front end, as the inbox resumes it, but not one lost
    with its tmux server (`lemonaid restore` brings those back) or one whose pane is there but
    can't be told apart. A lemon in WezTerm or cmux is shown by its front end.

    *known* is its row as last read, used only while the database is locked: tmux can say that
    the pane it records is still there, but not that the lemon is still in it. *acting* is entered
    around each switch, and may raise to stop it. *step* hears each step finish."""
    try:
        found = _row(channel, _LOCKED_AFTER_SECONDS)
    except sqlite3.Error as error:
        _log.info("looking %s up to jump to it: %s", channel, error)
        step("database gave no answer")
        if _locked(error) and _switched_from_memory(known, client, acting, step):
            return ""

        try:
            found = _row(channel, db.UI_TIMEOUT_SECONDS)
        except sqlite3.Error as error:
            _log.warning("could not look %s up to jump to it: %s", channel, error)
            return f"Could not switch to {known.name if known and known.name else channel}: {error}"

    step("database answered")
    if found is None:
        return f"No live lemon on {channel}"

    name = found.name or channel
    try:
        if found.switch_source == "tmux":
            problem = _switch(found, client, acting, step)
            if not problem:
                return ""
            if ended.lost(found.metadata) or not _pane_gone(found):
                return f"Can't jump to {name}: {problem}"

        metadata = {**found.metadata, "channel": channel}
        with acting():
            shown = handlers.handle_notification(
                metadata, config, switch_source=found.switch_source
            )
        step("front end answered")
    except (LookupError, ValueError, OSError, subprocess.SubprocessError, sqlite3.Error) as error:
        return f"Could not switch to {name}: {error}"
    return "" if shown else f"Could not switch to {name}"
