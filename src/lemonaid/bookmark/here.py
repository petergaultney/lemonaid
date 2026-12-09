"""The terminal the caller runs in, recorded the way a lemon's hook records its own."""

import os
import typing as ty

from ..lemon_watchers import common


def location() -> tuple[str, dict[str, ty.Any]]:
    """(switch_source, metadata) for the caller's tmux pane or cmux surface.

    Raises LookupError outside both, or when tmux can't say which pane this is.
    """
    switch_source = common.detect_terminal_switch_source()
    metadata: dict[str, ty.Any] = {"cwd": os.getcwd()}
    if tty := common.get_tty():
        metadata["tty"] = tty
    if switch_source == "cmux":
        metadata["cmux_surface"] = common.get_cmux_surface()
        return switch_source, metadata

    if switch_source != "tmux":
        raise LookupError("lemonaid mark works in a tmux pane or a cmux surface")

    order = common.get_tmux_session_order()
    pane = os.environ.get("TMUX_PANE")
    tty = common.get_tmux_pane_tty() or metadata.get("tty")
    server_pid = [*os.environ["TMUX"].split(","), ""][1]
    if order is None or not pane or not tty or not server_pid:
        raise LookupError("tmux did not say which pane this is")

    return switch_source, {
        **metadata,
        "tty": tty,
        "tmux_session": common.get_tmux_session_name() or "",
        "tmux_window": common.get_tmux_window_index() or "",
        "tmux_socket": common.get_tmux_socket() or "",
        "tmux_server_pid": server_pid,
        "tmux_session_order": list(order),
        "tmux_pane_identity": [pane, order[1]],
    }
