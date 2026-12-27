"""The line a restored lemon is started with, whatever terminal it goes back into."""

import shlex
import typing as ty
from collections import abc
from pathlib import Path

from ..config import Config
from ..harness import resume_lines
from ..inbox.db import Notification
from ..launch import command, harness_launches
from ..launch.restart import native
from ..resume import build_resume_command
from . import carried


class Launch(ty.NamedTuple):
    cwd: str
    line: str
    environment: dict[str, str]  # for the shell the line is typed into
    prompted: bool  # whether the line starts the lemon on the prompt it was given
    promptable: bool = True  # whether its harness takes a prompt typed into it
    # What a sandbox must let it write, for a shared server to load its session with (`preload`).
    writable: tuple[Path, ...] = ()


def preload(planned: Launch) -> str:
    """Load *planned*'s session on its harness's shared server with its settings, if it runs
    there. Returns why it couldn't, or "".

    A server that let the session go, as Codex's does a minute after its last terminal, would
    otherwise reload it without the writable roots the terminal can't pass. Call it just
    before typing the line, once the lemon's old process is gone.
    """
    server = harness_launches.server(planned.line)
    if server is None:
        return ""

    try:
        server.load(planned.line, planned.writable, Path(planned.cwd))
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

    A harness that takes no first prompt on resume is resumed without one, and says so in
    `prompted`.

    The line is `lemon start`'s, so a harness gets the same overrides that keep
    its dialogs from stopping it before it reads the prompt.
    *flags* are launch flags to carry over (`carried.flags`).
    """
    resumable = build_resume_command(config, notification.channel, notification.metadata)
    if resumable is None:
        return None

    cwd, argv = resumable
    harness = resume_lines.of(notification.channel)
    if harness.server_flag and harness.server_flag not in flags:
        flags = [*flags, *carried.server(harness, native.recorded_argv(notification.channel))]
    argv = carried.apply(harness, argv, flags)
    if dedicated:
        argv = harness_launches.of(notification.channel).dedicated(argv)
    prompted = bool(prompt) and harness.takes_prompt
    writable = command.writable_roots(config.tmux_session)
    line, environment = command.harness_line(
        shlex.join(argv), Path(cwd), prompt if prompted else "", writable
    )
    return Launch(cwd, line, environment, prompted, harness.takes_prompt, tuple(writable))
