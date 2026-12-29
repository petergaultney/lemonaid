"""Keeps what `scripts/sandbox` runs from delivering to a lemon outside the sandbox.

The sandbox has its own database, briefs and tmux server, but a harness keeps one list of
sessions for the whole machine, and copied inbox rows name the live terminals. So a sandbox
brief attached to a live session, as `brief new --self` run from one makes it, would get its
mail there. The script sets `LEMONAID_SANDBOX`, which whatever starts in the sandbox's tmux
server inherits, and delivery asks here first. Without it, nothing is refused.
"""

import os
from collections import abc
from pathlib import Path

from .harness import launch_args

ROOT = "LEMONAID_SANDBOX"  # the sandbox's directory, which holds its tmux server's socket


def _refusal(sandbox: str) -> str:
    return f"it runs outside the sandbox this command runs in ({sandbox})"


def refusal(pids: abc.Iterable[int]) -> str:
    """Why nothing may be sent to the session that *pids* run, or "". It is in the sandbox when
    each of them was started there; one with no known process is outside. *pids* is read only
    in a sandbox."""
    sandbox = os.environ.get(ROOT, "")
    if not sandbox:
        return ""

    started_in = {launch_args.environment(pid).get(ROOT) for pid in pids}
    return "" if started_in == {sandbox} else _refusal(sandbox)


def terminal_refusal(instance: str) -> str:
    """`refusal` for a lemon in the terminal *instance* (`Location.instance`), or ""."""
    sandbox = os.environ.get(ROOT, "")
    if not sandbox or (
        instance and Path(instance).resolve().is_relative_to(Path(sandbox).resolve())
    ):
        return ""

    return _refusal(sandbox)
