"""Runs a tmux command; callers outside `lemonaid/front_end/tmux/` go through this."""

import subprocess
from collections import abc

from . import navigation


def literal(arg: str) -> str:
    """*arg* as tmux's command line passes it on. tmux reads an argument ending in `;` as the
    end of a command, even after `--`, and one ending in `\\;` as the argument with a `;`
    in place of that pair, looking at one backslash only, so escaping a final `;` keeps
    every argument as it was."""
    return arg[:-1] + "\\;" if arg.endswith(";") else arg


def run(
    args: abc.Sequence[str],
    socket: str | None = None,
    *,
    check: bool = False,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `tmux *args` (against *socket* when given) with captured text output."""
    return subprocess.run(
        [*navigation.server_args(socket), *args],
        capture_output=True,
        text=True,
        check=check,
        timeout=timeout,
    )
