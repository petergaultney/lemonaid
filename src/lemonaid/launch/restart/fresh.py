"""The line a Codex lemon starts with on a new thread, in the pane of the one it replaces."""

import shlex
from collections import abc
from pathlib import Path

from ...config import Config
from ...restore import carried
from .. import command, handoff


def prompt(brief: Path | None) -> str:
    return handoff.first_prompt(handoff.Handoff(brief=brief), "")


def line(
    argv: abc.Sequence[str], directory: Path, first_prompt: str, config: Config
) -> tuple[str, dict[str, str]]:
    """The line for a new Codex thread with the model and reasoning effort of the live *argv*.

    The new thread runs in its own process, so it never joins the shared daemon, and its
    window stays matchable to its lemon.
    """
    if Path(argv[0]).name != "codex":
        raise ValueError("Cannot find the codex program in the lemon's command line")

    kept = carried.flags("codex", argv)
    flags = [
        part for i in range(0, len(kept), 2) if kept[i] != "--remote" for part in kept[i : i + 2]
    ]
    writable = command.codex_writable_roots(config.tmux_session)
    return command.harness_line(
        shlex.join([argv[0], "--no-daemon", *flags]), directory, first_prompt, writable
    )
