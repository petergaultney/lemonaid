"""The line a restored lemon is started with, whatever terminal it goes back into."""

import shlex
import typing as ty
from collections import abc
from pathlib import Path

from ..config import Config
from ..inbox.db import Notification
from ..launch import codex_hosted, command
from ..launch.restart import native
from ..resume import build_resume_command
from . import carried

# The harnesses whose resume command takes a first prompt as its last argument.
_PROMPTABLE = frozenset({"claude", "codex"})


class Launch(ty.NamedTuple):
    cwd: str
    line: str
    environment: dict[str, str]  # for the shell the line is typed into
    prompted: bool  # whether the line starts the lemon on the prompt it was given
    promptable: bool = True  # whether its harness takes a prompt typed into it
    # For a Codex on the shared daemon, the settings the daemon loads its thread with
    # (`preload`); a terminal there is refused some of them.
    daemon_flags: tuple[str, ...] = ()


def preload(planned: Launch) -> str:
    """Load *planned*'s thread on Codex's shared daemon with its settings, if it runs
    there. Returns why it couldn't, or "".

    A daemon that let the thread go, as it does a minute after its last terminal, would
    otherwise reload it without the writable roots the terminal can't pass. Call it just
    before typing the line, once the lemon's old process is gone.
    """
    if not codex_hosted.address(planned.line):
        return ""

    try:
        codex_hosted.load(planned.line, planned.daemon_flags, Path(planned.cwd))
    except ValueError as error:
        return str(error)

    return ""


def launch(
    notification: Notification,
    config: Config,
    prompt: str,
    *,
    dedicated: bool = False,
    flags: abc.Sequence[str] = (),
) -> Launch | None:
    """How to resume *notification*'s session starting on *prompt*, or None if it can't be.

    Only Claude and Codex take a first prompt on resume; any other harness is
    resumed without one, and says so in `prompted`.

    The line is `lemon start`'s, so a Codex gets the same overrides that keep
    its trust and update dialogs from stopping it before it reads the prompt.
    *flags* are launch flags to carry over (`carried.flags`).
    """
    resumable = build_resume_command(config, notification.channel, notification.metadata)
    if resumable is None:
        return None

    cwd, argv = resumable
    harness = notification.channel.partition(":")[0]
    if harness == "codex" and "--remote" not in flags:
        flags = [*flags, *carried.daemon(native.recorded_argv(notification.channel))]
    argv = carried.apply(harness, argv, flags)
    if dedicated and command.unclaimable(shlex.join(argv)):
        argv.insert(1, "--no-daemon")
    prompted = bool(prompt) and harness in _PROMPTABLE
    writable = command.codex_writable_roots(config.tmux_session)
    line, environment = command.harness_line(
        shlex.join(argv), Path(cwd), prompt if prompted else "", writable
    )
    daemon_flags = tuple(command.codex_flags(None, writable)) if codex_hosted.address(line) else ()
    return Launch(cwd, line, environment, prompted, harness in _PROMPTABLE, daemon_flags)
