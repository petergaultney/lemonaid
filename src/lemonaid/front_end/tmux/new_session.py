"""The windows of a tmux session lemonaid makes, and opening them.

lemonaid makes a session in three ways: `place open` and the inbox's history resume
(`session.create_session`), `lemon resume --recreate` and `tell --wake`
(`autoresume_tmux.recreate`), and `lemonaid restore` (`restore`). Each one takes its windows
from the default layout (the `[launch] shape`, or the legacy `default` template) and places
them by the same rule, `settle`, so a session looks the same however lemonaid made it.

A window's slot is its index less tmux's `base-index`. A layout window wants the slot of
its position in the layout. It gets that slot unless a lemon already holds it, as a lemon
that restore put back at its recorded index can, and then it gets the lowest free slot.

A session that is made before its lemon starts, as `autoresume_tmux.recreate` makes one,
holds the lemon window as a shell, so the lemon window is never empty in the meantime,
even in a one-window layout. The maker passes that shell's pane to the start that follows
it. A later start never looks for the shell, because a person may be using it by then.
"""

import itertools
import subprocess
import types
import typing as ty
from collections import abc

from ...config import TmuxSessionConfig
from ...launch import resolve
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


def _default_layout(config: TmuxSessionConfig) -> resolve.Resolved | None:
    if not resolve.configured(config):
        return None

    try:
        return resolve.resolve(config)
    except ValueError:
        return None


def others(config: TmuxSessionConfig) -> list[Window]:
    """The default layout's windows other than its lemon window, in layout order; none
    without a default layout."""
    resolved = _default_layout(config)
    if resolved is None:
        return []

    return [
        Window(position, line)
        for position, line in enumerate(resolved.windows)
        if position != resolved.lemon_window
    ]


def lemon_slot(config: TmuxSessionConfig) -> int | None:
    """The default layout's lemon window, or None without a default layout."""
    resolved = _default_layout(config)
    return resolved.lemon_window if resolved else None


def settle(windows: abc.Sequence[Window], held: abc.Set[int]) -> list[Window]:
    """*windows*, each in its own slot unless *held* takes it, and then in the lowest slot
    that neither *held* nor another window takes."""
    taken = set(held) | {w.slot for w in windows if w.slot not in held}
    free = (s for s in itertools.count() if s not in taken)
    return [w if w.slot not in held else w._replace(slot=next(free)) for w in windows]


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
    """Open *window* in *session*, a tmux target such as `=name` or a session id, in
    *cwd*: why not, or "".

    Like the session's first window, it starts a shell and the line is typed into it, so
    the shell stays when the line's program exits. tmux refuses an index that is taken.
    """
    pane, why = _tmux(
        socket,
        "new-window",
        "-d",
        "-t",
        f"{session}:{base + window.slot}",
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
        if why := _open(f"={name}", cwd, window, base, socket):
            return base, why

    return base, ""


def add(session: str, cwd: str, windows: abc.Sequence[Window], socket: str | None = None) -> None:
    """Open *windows* in the running *session*, a tmux target such as a session id, in
    *cwd*, placed by `settle` around the windows it has now. A window that can't be
    opened is logged and skipped."""
    base = base_index(socket)
    shown, _ = _tmux(socket, "list-windows", "-t", session, "-F", "#{window_index}")
    held = {int(index) - base for index in shown.split() if index.isdigit()}
    for window in settle(windows, held):
        if why := _open(session, cwd, window, base, socket):
            _log.warning("could not open a layout window in %s: %s", session, why)


def pane(window: str, socket: str | None = None) -> str:
    """The id of *window*'s first pane, or "" when tmux can't name it."""
    shown, _ = _tmux(socket, "list-panes", "-t", window, "-F", "#{pane_id}")
    return next(iter(shown.split()), "")
