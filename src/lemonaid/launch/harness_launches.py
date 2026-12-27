"""Which harness a command line or a channel starts."""

import shlex
from pathlib import Path

from . import claude_launch, codex_launch
from .harness_launch import HarnessLaunch, SharedServer

_ALL = (claude_launch.LAUNCH, codex_launch.LAUNCH)


def of(channel: str) -> HarnessLaunch:
    name = channel.partition(":")[0]
    return next((each for each in _ALL if each.name == name), HarnessLaunch(name))


def running(program: str, directory: Path) -> HarnessLaunch:
    """The harness that *program* is, or becomes, when run in *directory*."""
    return next((each for each in _ALL if each.runs(program, directory)), HarnessLaunch(""))


def starting(line: str, directory: Path) -> HarnessLaunch:
    """The harness *line* starts in *directory*, itself or through a script that becomes it."""
    try:
        words = shlex.split(line)
    except ValueError:
        return HarnessLaunch("")

    return running(words[0], directory) if words else HarnessLaunch("")


def server(line: str) -> SharedServer | None:
    """The shared server *line* runs its session on. The harness may come after a wrapper, as in
    `env -u VAR codex ...`."""
    return next((each.server for each in _ALL if each.server and each.server.address(line)), None)


def unclaimable(line: str) -> str:
    """Why a brief waiting on a window can't reach the lemon *line* starts, or ""."""
    return next((why for each in _ALL if (why := each.unclaimable(line))), "")
