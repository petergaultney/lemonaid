"""Where the Codex session a hook fires for is running: its tty and tmux or WezTerm pane."""

import os
from typing import Any

from ... import launch_token
from ...front_end import wezterm
from ...front_end.tmux import adapter
from ...lemon_watchers import (
    get_cmux_surface,
    get_tmux_pane_tty,
    get_tmux_session_name,
    get_tmux_session_order,
    get_tmux_socket,
    get_tmux_window_index,
    get_tty,
)
from . import hosting, processes

# False marks a lemon that runs its own Codex server, whose thread the Codex app can't join.
DAEMON_KEY = "codex_daemon"


def _metadata(switch_source: str) -> dict[str, Any]:
    token = launch_token.metadata()
    tty = get_tty() or (get_tmux_pane_tty() if switch_source == "tmux" else None)
    if not tty:
        return token

    metadata: dict[str, Any] = {"tty": tty, **token}
    if surface := get_cmux_surface():
        metadata["cmux_surface"] = surface
    if switch_source == "wezterm":
        metadata.update(wezterm.location.metadata())
    if switch_source != "tmux":
        return metadata

    if tmux_session := get_tmux_session_name():
        metadata["tmux_session"] = tmux_session
    if window := get_tmux_window_index():
        metadata["tmux_window"] = window
    if socket := get_tmux_socket():
        metadata["tmux_socket"] = socket
    if session_order := get_tmux_session_order():
        metadata["tmux_session_order"] = list(session_order)
        if pane := os.environ.get("TMUX_PANE"):
            metadata["tmux_pane_identity"] = [pane, session_order[1]]
    return metadata


def _hosted(thread: str) -> tuple[str, dict[str, Any]]:
    """Where the terminal showing *thread* is, found by the thread its command line resumes,
    with the launch token lemonaid recorded for the thread; ("unknown", {}) with none.

    Only a terminal lemonaid started on the daemon (`launch/codex_hosted.py`) names its thread
    on its command line; any other thread there stays unplaced.
    """
    terminals = {
        each.tty for each in processes.running() or [] if each.thread == thread and each.tty
    }
    if len(terminals) != 1:
        return "unknown", {}

    found = adapter.relocation().location("", f"/dev/{terminals.pop().removeprefix('/dev/')}")
    token = launch_token.recorded(thread)
    return (
        "tmux" if "tmux_session" in found else "unknown",
        {**found, **({launch_token.METADATA_KEY: token} if token else {})},
    )


def place(switch_source: str, thread: str) -> tuple[str, dict[str, Any]]:
    """The hook's terminal, and its launch token, tty and tmux or WezTerm identity as inbox
    row metadata, with whether the thread runs on the shared daemon (`DAEMON_KEY`).

    Under the daemon, the tty and environment found are the daemon's, not this
    session's; recording them would put every Codex session in one pane, so the thread's
    own terminal is looked up instead. Otherwise the hook runs in the session's own pane,
    and the tmux session identity keeps a later TTY reuse from making another Codex
    session look like this one.
    """
    if hosting.under_app_server():
        found, metadata = _hosted(thread)
        return found, {**metadata, DAEMON_KEY: True}

    return switch_source, {**_metadata(switch_source), DAEMON_KEY: False}
