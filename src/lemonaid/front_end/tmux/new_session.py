"""Making a tmux session with a window for each line of a layout.

A window's slot is its index less tmux's `base-index`, which `build` reads only once the
session exists, so a server it started has read its config.
"""

import subprocess
import types
import typing as ty
from collections import abc

from ...launch import window as launch_window
from ...log import get_logger
from . import command

_log = get_logger("tmux.new_session")

_TIMEOUT_SECONDS = 5
_NO_ENVIRONMENT: abc.Mapping[str, str] = types.MappingProxyType({})


class Window(ty.NamedTuple):
    slot: int  # its index less the server's base-index
    line: str = ""  # what to type into its shell; "" leaves a shell
    environment: abc.Mapping[str, str] = _NO_ENVIRONMENT  # what its shell starts with


def _tmux(socket: str | None, *args: str) -> tuple[str, str]:
    """(what `tmux *args` printed, why it failed or "")."""
    try:
        done = command.run(args, socket, timeout=_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as e:
        return "", str(e)

    if done.returncode:
        return "", (done.stderr or "").strip() or f"exit {done.returncode}"

    return (done.stdout or "").strip(), ""


def base_index(socket: str | None = None) -> int:
    """The server's `base-index`, or 0 when it can't be read."""
    shown, _ = _tmux(socket, "show-option", "-gv", "base-index")
    return int(shown) if shown.isdigit() else 0


def _type(target: str, line: str, socket: str | None) -> None:
    """Type *line* into *target*'s shell. A failure is logged: the window stays a shell."""
    if line.strip() and (why := _tmux(socket, "send-keys", "-t", target, line, "Enter")[1]):
        _log.warning("could not type into %s: %s", target, why)


def _open(session: str, cwd: str, window: Window, base: int, socket: str | None) -> str:
    """Open *window* in *session*, in *cwd*: why not, or "".

    Like the session's first window, it starts a shell and the line is typed into it, so
    the shell stays when the line's program exits. tmux refuses an index that is taken.
    """
    pane, why = _tmux(
        socket,
        "new-window",
        "-d",
        "-t",
        f"={session}:{base + window.slot}",
        "-c",
        cwd,
        *launch_window.environment_args(window.environment),
        "-P",
        "-F",
        "#{pane_id}",
    )
    if why or not pane:
        return why or "tmux named no pane"

    _type(pane, window.line, socket)
    return ""


def build(
    name: str, cwd: str, windows: abc.Sequence[Window], socket: str | None = None
) -> tuple[int, str]:
    """Make session *name* in *cwd* with *windows*, each at base-index plus its slot:
    (the server's base-index, why not or "").

    With no windows, the session is one shell. A slot no window takes stays free, so a
    lemon opened later at the lowest free index lands there.
    """
    first, *rest = windows or [Window(0)]
    made, why = _tmux(
        socket,
        "new-session",
        "-d",
        "-s",
        name,
        "-c",
        cwd,
        *launch_window.environment_args(first.environment),
        "-P",
        "-F",
        "#{window_id}",
    )
    if why:
        return 0, why

    # new-session's -e sets the session's environment, which every later window would
    # inherit; the first window's shell already has it.
    for variable in first.environment:
        _tmux(socket, "set-environment", "-u", "-t", f"={name}", variable)

    # Read after new-session, so a server this started has read its config.
    base = base_index(socket)
    target = f"={name}:{base + first.slot}"
    if first.slot and (why := _tmux(socket, "move-window", "-s", made, "-t", target)[1]):
        return base, why

    _type(target, first.line, socket)
    for window in rest:
        if why := _open(name, cwd, window, base, socket):
            return base, why

    return base, ""
