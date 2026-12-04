"""Summoning the grove also brings up the follow pane, for those who opt in."""

import os
import subprocess
import sys

from ...config import load_config
from . import command, scratch, scratch_brief, scratch_geometry

_OPENED = ("shown", "created")


def ensure() -> None:
    """Never hides the pane."""
    config = load_config().tmux_session
    if not config.grove_brings_follow_pane:
        return

    scratch.bootstrap_follow(config.follow_scratch)
    position = scratch.current_position(config.scratch_position)
    result = scratch.ensure_scratch(scratch_geometry.size(config, position), position)
    if config.scratch_view == "brief" and result in _OPENED:
        scratch_brief.show_here()


def ensure_over(client: str) -> None:
    """`ensure` for the window of tmux *client* (a tty), from a process that runs in no window of
    that client, as the grove window does. Returns without waiting for it.
    """
    if not load_config().tmux_session.grove_brings_follow_pane or not client:
        return

    # `display-message -c` would still target this process's own (hidden) session's pane.
    clients = command.run(["list-clients", "-F", "#{client_tty}\t#{client_session}"]).stdout
    sessions = dict(line.split("\t", 1) for line in clients.splitlines() if "\t" in line)
    if not (session := sessions.get(client)):
        return

    pane = command.run(["display-message", "-t", f"={session}:", "-p", "#{pane_id}"]).stdout.strip()
    if not pane:
        return

    subprocess.Popen(
        [sys.executable, "-m", "lemonaid.cli", "tmux", "grove-follow"],
        env={**os.environ, "TMUX_PANE": pane},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
