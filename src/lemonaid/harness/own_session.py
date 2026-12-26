"""The harness session a process runs in, from the variable each harness sets for its commands.

A process inherits its starter's environment, so both can be set: Codex's shared daemon,
started from a command inside a Claude session, hands that session's
`CLAUDE_CODE_SESSION_ID` to every Codex lemon on it. Then the nearest harness among the
process's ancestors decides.
"""

import os
import subprocess
from collections import abc

from ..launch.restart import process
from ..log import get_logger
from . import programs

_log = get_logger("harness.own_session")


def _ancestor_executables() -> list[str]:
    try:
        return [each.executable for each in process.ancestry(os.getppid())]
    except (OSError, subprocess.SubprocessError) as error:
        _log.info("could not read this process's ancestry: %s", error)
        return []


def _nearest(executables: abc.Iterable[str]) -> str:
    """The harness of the first of *executables*, nearest first, that is one; "" if none."""
    return next(
        (
            each.name
            for path in executables
            for each in programs.every()
            if each.runs_commands(path)
        ),
        "",
    )


def own(
    env: abc.Mapping[str, str],
    ancestors: abc.Callable[[], abc.Iterable[str]] | None = None,
) -> tuple[str, str]:
    """(its harness, its session ID) for the session *env* names, or ("", "").

    *ancestors* gives the ancestors' executables, nearest first (by default this process's);
    it is asked only when *env* names a session of more than one harness. When they don't
    settle it, the one whose server kept its starter's environment wins.
    """
    found = {
        each.name: session
        for each in programs.every()
        if (session := env.get(each.session_variable))
    }
    if len(found) > 1:
        nearest = _nearest((ancestors or _ancestor_executables)())
        if nearest not in found:
            nearest = next(p.name for p in programs.every() if p.keeps_starters_environment)
        return nearest, found[nearest]

    return next(iter(found.items()), ("", ""))
