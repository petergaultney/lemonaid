"""Keeps what `scripts/sandbox` runs from acting on a lemon or directory outside the sandbox.

The sandbox has its own database, briefs and tmux server, but a harness keeps one list of
sessions for the whole machine, and copied inbox rows name the live terminals. So a sandbox
brief attached to a live session, as `brief new --self` run from one makes it, would get its
mail there, and `lemon end` would stop it. The copied config names your real place roots and
PO box folders too. The script sets `LEMONAID_SANDBOX`, which whatever starts in the sandbox's
tmux server inherits, and each command that would act on one of these asks here first. Without
it, nothing is refused.
"""

import os
from collections import abc
from pathlib import Path

from .harness import launch_args

ROOT = "LEMONAID_SANDBOX"  # the sandbox's directory, which holds its tmux server's socket


def active() -> bool:
    return bool(os.environ.get(ROOT))


def _refusal(sandbox: str) -> str:
    return f"it runs outside the sandbox this command runs in ({sandbox})"


def _contains(sandbox: str, path: str | Path) -> bool:
    return Path(path).resolve().is_relative_to(Path(sandbox).resolve())


def refusal(pids: abc.Iterable[int]) -> str:
    """Why the session that *pids* run may be neither messaged nor stopped, or "". It is in
    the sandbox when each of them was started there; one with no known process is outside.
    *pids* is read only in a sandbox."""
    sandbox = os.environ.get(ROOT, "")
    if not sandbox:
        return ""

    started_in = {launch_args.environment(pid).get(ROOT) for pid in pids}
    return "" if started_in == {sandbox} else _refusal(sandbox)


def terminal_refusal(instance: str) -> str:
    """`refusal` for a lemon in the terminal *instance* (`Location.instance`), or ""."""
    sandbox = os.environ.get(ROOT, "")
    if not sandbox or (instance and _contains(sandbox, instance)):
        return ""

    return _refusal(sandbox)


def directory_refusal(*directories: Path) -> str:
    """Why nothing may be created, changed or removed in one of *directories*, or ""."""
    sandbox = os.environ.get(ROOT, "")
    if not sandbox:
        return ""

    outside = next((d for d in directories if not _contains(sandbox, d)), None)
    return f"{outside} is outside the sandbox this command runs in ({sandbox})" if outside else ""
