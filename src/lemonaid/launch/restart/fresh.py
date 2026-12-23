"""The line a Codex lemon starts with on a new thread, in the pane of the one it replaces."""

import shlex
from collections import abc
from pathlib import Path

from ...config import Config
from ...restore import carried
from .. import command, handoff


def prompt(brief: Path | None) -> str:
    """The first prompt of a lemon restarted on a new thread: its brief's task, or none."""
    return handoff.first_prompt(handoff.Handoff(brief=brief), "")


def line(
    argv: abc.Sequence[str], directory: Path, first_prompt: str, config: Config
) -> tuple[str, dict[str, str]]:
    """The line for a new Codex thread with the model and config flags of the live *argv*.

    The shared-daemon address is left out: the new thread runs in its own process, and
    the daemon would need its thread loaded first, as `hosted.bind` does.
    """
    if Path(argv[0]).name != "codex":
        raise ValueError("Cannot find the codex program in the lemon's command line")

    kept = carried.flags("codex", argv)
    flags = [
        part for i in range(0, len(kept), 2) if kept[i] != "--remote" for part in kept[i : i + 2]
    ]
    writable = command.codex_writable_roots(config.tmux_session)
    return command.harness_line(shlex.join([argv[0], *flags]), directory, first_prompt, writable)
