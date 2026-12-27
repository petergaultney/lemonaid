"""Stopping the thread of an ending Codex lemon on the shared daemon that hosts it.

The daemon, not the lemon's terminal, runs a hosted lemon's turns. A turn in progress
keeps running there after `lemon end` or `place toss` closes the terminal, with no pane,
brief or place, and its hooks bring back the inbox card lemonaid archived. Interrupting
it leaves the thread idle, and the daemon unloads it once no client has it open.
"""

import shlex
from collections import abc

from ..harness.claude import launch_args
from ..harness.codex import daemon, location, processes
from ..inbox import db
from ..log import get_logger
from . import codex_hosted
from .restart import native

_log = get_logger("launch.codex_hosted_stop")

_PREFIX = "codex:"


def _address(thread: str, terminal: int | None) -> str:
    """The daemon *thread*'s terminal joined: from its live process with pid *terminal*,
    else from the command line lemonaid recorded for it, else the default daemon."""
    argv = (launch_args.argv(terminal) if terminal else []) or native.recorded_argv(
        _PREFIX + thread
    )
    return codex_hosted.address(shlex.join(argv)) or daemon.SCHEME


def find(rows: abc.Iterable[db.Notification]) -> dict[str, str]:
    """{thread: daemon address} for each of *rows* whose Codex lemon runs on the shared daemon.

    The address is the one its terminal's `--remote` names. Call this while the terminals
    still run.
    """
    hosting = [
        row.channel.removeprefix(_PREFIX)
        for row in rows
        if row.channel.startswith(_PREFIX) and row.metadata.get(location.DAEMON_KEY) is True
    ]
    if not hosting:
        return {}

    terminals = {each.thread: each.pid for each in processes.running() or [] if each.tty}
    return {thread: _address(thread, terminals.get(thread)) for thread in hosting}


def stop(threads: abc.Mapping[str, str]) -> list[str]:
    """Interrupt each of *threads* ({thread: daemon address}); a line for each one stopped or not."""
    lines = []
    for thread, address in threads.items():
        try:
            held = daemon.interrupt(address, thread)
        except daemon.Unreachable as error:
            _log.warning("could not stop thread %s on the Codex daemon: %s", thread, error)
            lines.append(f"left its Codex thread {thread} on the Codex daemon: {error}")
            continue

        if held:
            lines.append(f"interrupted its Codex thread {thread} on the Codex daemon")
    return lines
