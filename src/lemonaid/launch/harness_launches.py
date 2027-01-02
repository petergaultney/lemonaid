"""Which harness a command line or a channel starts.

A *harness* given with a line is the one its preset says the line's program starts, or "" when
nothing says. The line is then read as if it ran that harness by its own name.
"""

import shlex
from collections import abc
from pathlib import Path

from . import claude_launch, codex_launch
from .harness_launch import HarnessLaunch, SharedServer
from .model_choice import Choice, applied

_ALL = (claude_launch.LAUNCH, codex_launch.LAUNCH)


def of(channel: str) -> HarnessLaunch:
    name = channel.partition(":")[0]
    return next((each for each in _ALL if each.name == name), HarnessLaunch(name))


def running(program: str, directory: Path) -> HarnessLaunch:
    """The harness that *program* is, or becomes, when run in *directory*."""
    return next((each for each in _ALL if each.runs(program, directory)), HarnessLaunch(""))


def anywhere(program: str) -> HarnessLaunch:
    """The harness *program* starts whichever directory it runs in. A script at a relative or
    `~` path could be a different one there, so such a path counts only by its name."""
    path = Path(program)
    if "/" in program and not path.is_absolute():
        return next((each for each in _ALL if each.name == path.name), HarnessLaunch(""))

    return running(program, Path.cwd())


def named(name: str) -> HarnessLaunch:
    """The harness called *name*, for a preset whose `command` starts it. Raises ValueError."""
    for each in _ALL:
        if each.name == name:
            return each

    raise ValueError(
        f"A preset with a `command` must name the harness it starts as `harness`: "
        f"{' or '.join(each.name for each in _ALL)}, not {name!r}"
    )


def starting(line: str, directory: Path, harness: str = "") -> HarnessLaunch:
    """The harness *line* starts in *directory*, itself or through a script that becomes it."""
    if harness:
        return named(harness)

    try:
        words = shlex.split(line)
    except ValueError:
        return HarnessLaunch("")

    return running(words[0], directory) if words else HarnessLaunch("")


def under(line: str, program: str) -> str:
    """*line*, one simple command, with *program* in place of the one it runs; "" keeps it."""
    return shlex.join([program, *shlex.split(line)[1:]]) if program else line


def chosen(program: str, args: abc.Sequence[str], choice: Choice, harness: str = "") -> list[str]:
    """*args* with the model and effort of *choice* as the harness *program* starts takes them.
    Raises ValueError when that harness is unknown."""
    if not any(choice):
        return list(args)

    launch = named(harness) if harness else anywhere(program)
    if launch.model is None or launch.effort is None:
        raise ValueError(
            f"Can't set a model or effort for {program!r}: lemonaid doesn't know which harness "
            "it starts. Give its preset that `harness`, and the program as its `command`"
        )

    return applied(applied(args, launch.effort, choice.effort), launch.model, choice.model)


def server(line: str, harness: str = "") -> SharedServer | None:
    """The shared server *line* runs its session on. The harness may come after a wrapper, as in
    `env -u VAR codex ...`."""
    line = under(line, harness)
    return next((each.server for each in _ALL if each.server and each.server.address(line)), None)


def unclaimable(line: str, harness: str = "") -> str:
    """Why a brief waiting on a window can't reach the lemon *line* starts, or ""."""
    line = under(line, harness)
    return next((why for each in _ALL if (why := each.unclaimable(line))), "")


def bind(
    found: SharedServer,
    line: str,
    writable: abc.Sequence[Path],
    directory: Path,
    name: str,
    token: str,
    tracked: bool,
    harness: str = "",
) -> str:
    """`SharedServer.bind` for *line*, which still runs its own program."""
    bound = found.bind(under(line, harness), writable, directory, name, token, tracked)
    return under(bound, shlex.split(line)[0]) if harness else bound
