"""The shell commands a session ran, as its transcript records them, which a pattern's
`after_command` looks for.

A command is searched as the harness wrote it down: a Claude `Bash` call's command, or a
Codex shell call's command line. Codex's `exec` tool runs a script that calls its shell
tool, so the whole script is the command. Subagents' calls are left out, as their
messages are.
"""

import json
import time
from collections import abc

from ..log import get_logger
from . import search
from .patterns import Pattern

_log = get_logger("rules.commands")

_CODEX_SHELLS = frozenset({"exec_command", "shell", "shell_command"})


def claude(entry: dict) -> abc.Iterator[str]:
    """The commands in one entry of a Claude transcript."""
    if entry.get("type") != "assistant" or entry.get("isSidechain"):
        return

    for block in (entry.get("message") or {}).get("content") or []:
        bash = isinstance(block, dict) and block.get("name") == "Bash"
        if bash and isinstance(command := (block.get("input") or {}).get("command"), str):
            yield command


def _line(command: object) -> str:
    if isinstance(command, list):
        return " ".join(str(each) for each in command)

    return command if isinstance(command, str) else ""


def _arguments(raw: object) -> str:
    try:
        arguments = json.loads(raw) if isinstance(raw, str) else {}
    except json.JSONDecodeError:
        return ""

    if not isinstance(arguments, dict):
        return ""

    return _line(arguments.get("cmd") or arguments.get("command"))


def codex(entry: dict) -> abc.Iterator[str]:
    """The commands in one entry of a Codex rollout."""
    payload = entry.get("payload") or {}
    if entry.get("type") != "response_item" or not isinstance(payload, dict):
        return

    kind = payload.get("type")
    if kind == "custom_tool_call" and payload.get("name") == "exec":
        command = _line(payload.get("input"))
    elif kind == "function_call" and payload.get("name") in _CODEX_SHELLS:
        command = _arguments(payload.get("arguments"))
    elif kind == "local_shell_call":
        command = _line((payload.get("action") or {}).get("command"))
    else:
        return

    if command:
        yield command


def opened(
    patterns: abc.Sequence[Pattern], ran: abc.Iterable[str], seconds: float, deadline: float
) -> set[str]:
    """The ids of *patterns* whose `after_command` matches one of the commands the session
    *ran*. Reading the commands and every search end by *deadline*, a `time.monotonic()`
    time, and each search gets at most *seconds*; a pattern not opened by then stays
    closed, and is logged."""
    try:
        with search.limit(deadline - time.monotonic()):
            commands = list(ran)
    except search.TooSlow:
        ids = ", ".join(pattern.id for pattern in patterns)
        _log.warning("out of time reading the session's commands, so %s stay closed", ids)
        return set()

    found = set()
    for pattern in patterns:
        left = min(seconds, deadline - time.monotonic())
        try:
            if search.in_any(pattern.after_command, commands, left):
                found.add(pattern.id)
        except search.TooSlow:
            _log.warning("%s stays closed: its after_command ran out of time", pattern.id)
    return found


def met(pattern: Pattern, opened: abc.Container[str]) -> bool:
    """Whether *pattern* needs no command, or the session ran the one it needs."""
    return not pattern.after_command or pattern.id in opened
