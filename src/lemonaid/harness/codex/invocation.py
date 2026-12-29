"""Whether the `codex` command above a hook runs its thread headless, as `codex exec` does.

Codex stores how a thread started (`stored.Thread.source`), not how it runs now: `codex
resume <thread>` opens a thread that a `codex exec` run started in a terminal. A hook is a
child of the `codex` command that fired it. On the shared daemon, that command is `codex
app-server`, which a terminal drives.
"""

import itertools
import os
import re
import subprocess
from collections import abc
from pathlib import Path

from ...launch.restart import process
from ...log import get_logger
from .. import launch_args

_log = get_logger("codex.invocation")

_EXEC = frozenset({"exec", "e"})  # `e` is Codex's alias for `exec`

# Codex CLI 0.174.0's subcommands and their aliases, from `codex --help`
_SUBCOMMANDS = frozenset(
    {
        *_EXEC,
        *("agents", "review", "login", "logout", "mcp", "plugin", "app-server"),
        *("remote-control", "app", "completion", "update", "doctor", "sandbox", "debug"),
        *("apply", "a", "resume", "queue", "archive", "delete", "migrate-rollouts"),
        *("migrate-nfs-db", "unarchive", "fork", "cloud", "exec-server", "features", "help"),
    }
)
# The options before a subcommand that take one value, from the same `--help`
_VALUED = frozenset(
    {
        *("-c", "--config", "--enable", "--disable", "--remote", "--remote-auth-token-env"),
        *("--env", "-m", "--model", "--local-provider", "-p", "--profile", "-s", "--sandbox"),
        *("-C", "--cd", "--add-dir", "-a", "--ask-for-approval"),
    }
)
# The image list takes values up to the next option, whatever their names. A lone `-` is
# a value there too. Attached (`-ia.png`), the list takes one.
_IMAGES = frozenset({"-i", "--image"})
# The CLI's file name: `codex`, or a release binary's, such as `codex-aarch64-apple-darwin`.
# Linux's `ps` cuts a name to 15 characters, as in `codex-x86_64-un`. A helper binary such as
# `codex-exec-server` doesn't match.
_CLI = re.compile(r"codex(-(aarch64|x86_64)-[\w-]+)?")


def _option(arg: str) -> bool:
    """A lone `-`, as for stdin, is a value."""
    return arg.startswith("-") and arg != "-"


def _arguments(command: abc.Sequence[str]) -> abc.Iterator[str]:
    """The options and positionals after the program, without option values, up to `--`."""
    rest: abc.Iterator[str] = iter(command[1:])
    while (arg := next(rest, None)) is not None:
        if arg == "--":
            return

        yield arg
        if arg in _IMAGES:
            rest = itertools.dropwhile(lambda value: not _option(value), rest)
        elif arg in _VALUED:
            next(rest, None)


def _subcommand(command: abc.Sequence[str]) -> str:
    """The subcommand Codex runs; "" for none. Codex takes one prompt before a subcommand, as
    in `codex -ia.png b.png exec`, so a subcommand is the first or second positional.

    A value option that Codex adds later can hide `exec`. The thread then counts as interactive
    and keeps its row, as before lemonaid skipped exec threads.
    """
    positionals = (arg for arg in _arguments(command) if not _option(arg))
    first, second = itertools.islice(itertools.chain(positionals, ("", "")), 2)
    return first if first in _SUBCOMMANDS else second if second in _SUBCOMMANDS else ""


def command() -> list[str]:
    """The argv of the nearest `codex` process above this hook; [] when there is none, or
    when the process table can't be read, as in a sandbox that denies `ps`."""
    try:
        return next(
            (
                launch_args.argv(each.pid)
                for each in process.ancestry(os.getppid())
                if _CLI.fullmatch(Path(each.executable).name)
            ),
            [],
        )
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        _log.warning("cannot read the processes above this hook: %s", error)
        return []


def own_server(command: abc.Sequence[str]) -> bool:
    """Whether *command*, a `codex` process's argv, keeps it off the shared daemon. A bare
    `codex` doesn't: it joins a daemon that runs."""
    return "--no-daemon" in _arguments(command)


def headless(command: abc.Sequence[str]) -> bool:
    """Whether a thread that a `codex exec` run started still runs headless under *command*,
    the argv of the `codex` process above its hook. With no such command, the thread's origin
    decides."""
    return not command or _subcommand(command) in _EXEC
