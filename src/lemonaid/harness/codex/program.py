"""Codex's processes, its shared app-server among them, and the threads they run."""

import os
import subprocess
from collections import abc
from pathlib import Path

from ...inbox import db
from ...inbox.channel import full_channel_id
from ..program import Program
from . import channels, processes, threads, untracked

_PS_TIMEOUT_SECONDS = 2


def _runs(executable: str) -> bool:
    return Path(executable).name == "codex"


def _runs_commands(executable: str) -> bool:
    """Codex runs commands from helpers such as `codex-code-mode-host`."""
    return Path(executable).name.startswith("codex")


def _channel(session_id: str | None) -> str:
    return full_channel_id("codex", session_id)


def _ttys() -> dict[str, set[str]] | None:
    return processes.thread_ttys()


def _session(row: db.Notification, known: abc.Iterable[str]) -> str:
    return channels.thread(row.channel)


def _showing(thread: str) -> int | None:
    """The pid of the terminal process showing *thread*, which Codex's shared daemon runs.

    The daemon itself is never recorded as a thread's process: it runs every thread on
    it, and stopping it to restart one lemon would stop them all.
    """
    return next(
        (each.pid for each in processes.running() or [] if each.thread == thread and each.tty), None
    )


def _started(thread: str) -> bool:
    """Whether *thread* is a top-level one that has started; it has no inbox row until its
    first turn ends."""
    found = threads.get([thread], running=True).get(thread)
    return found is not None and not found.parent


def _on_daemon(tty: str) -> bool:
    """Whether the Codex on *tty* was started without `--no-daemon`, or that can't be told.

    Only the Codex executable's own arguments count: the shell and anything else on
    the tty can mention the flag too.
    """
    try:
        result = subprocess.run(
            ["ps", "-t", tty.removeprefix("/dev/"), "-o", "args="],
            capture_output=True,
            text=True,
            timeout=_PS_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return True

    codex = [
        words
        for words in (line.split() for line in result.stdout.splitlines())
        if words and os.path.basename(words[0]) == "codex"
    ]
    return not codex or any("--no-daemon" not in words for words in codex)


PROGRAM = Program(
    "codex",
    _channel,
    "CODEX_THREAD_ID",
    _runs,
    _runs_commands,
    keeps_starters_environment=True,
    ttys=_ttys,
    session=_session,
    is_shared_server=untracked.is_app_server,
    on_shared_server=_on_daemon,
    showing=_showing,
    started=_started,
)
