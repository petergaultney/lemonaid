"""The key tmux's prefix is, which the grove window sees again when it has the keyboard."""

import subprocess

from ...log import get_logger
from . import command

_log = get_logger("tmux.summon_prefix")


def prefix_key() -> str:
    """tmux's prefix when it is a single plain character (a backtick, say), else empty: a Ctrl or Meta
    prefix reaches the page as a modified key, which this does not follow."""
    try:
        shown = command.run(["show-options", "-gv", "prefix"], timeout=2).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        _log.warning("could not read tmux's prefix: %s", e)

        return ""

    return shown if len(shown) == 1 else ""
