"""The harness session a process runs in, from the variable each harness sets for its commands.

A process inherits its starter's environment, so both can be set: Codex's shared daemon,
started from a command inside a Claude session, hands that session's
`CLAUDE_CODE_SESSION_ID` to every Codex lemon on it. Then the nearest harness among the
process's ancestors decides.
"""

import os
import subprocess
from collections import abc
from pathlib import Path

from ..launch.restart import process
from ..log import get_logger

_log = get_logger("harness.own_session")

CLAUDE = "CLAUDE_CODE_SESSION_ID"
CODEX = "CODEX_THREAD_ID"


def _harness(executable: str) -> str:
    """ "claude", "codex", or "" for an executable that is neither. Claude Code may name
    itself by its version number; Codex runs commands from helpers such as
    `codex-code-mode-host`."""
    name = Path(executable).name
    if name.startswith("codex"):
        return "codex"

    if name == "claude" or (name.replace(".", "").isdigit() and "." in name):
        return "claude"

    return ""


def _ancestor_executables() -> list[str]:
    try:
        return [each.executable for each in process.ancestry(os.getppid())]
    except (OSError, subprocess.SubprocessError) as error:
        _log.info("could not read this process's ancestry: %s", error)
        return []


def _nearest(executables: abc.Iterable[str]) -> str:
    """The harness of the first of *executables*, nearest first, that is one; "" if none."""
    return next((found for each in executables if (found := _harness(each))), "")


def own(
    env: abc.Mapping[str, str],
    ancestors: abc.Callable[[], abc.Iterable[str]] | None = None,
) -> tuple[str, str]:
    """("claude" or "codex", its session ID) for the session *env* names, or ("", "").

    *ancestors* gives the ancestors' executables, nearest first (by default this process's);
    it is asked only when *env* names a session of each harness. Codex wins when they don't
    settle it.
    """
    claude, codex = env.get(CLAUDE, ""), env.get(CODEX, "")
    if claude and codex:
        return (
            ("claude", claude)
            if _nearest((ancestors or _ancestor_executables)()) == "claude"
            else ("codex", codex)
        )

    if claude:
        return "claude", claude

    return ("codex", codex) if codex else ("", "")
