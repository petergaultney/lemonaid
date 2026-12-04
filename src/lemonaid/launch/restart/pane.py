"""Socket-explicit pane inspection and guarded replacement."""

import dataclasses
import time

from ...harness.claude import launch_args
from .. import window
from . import process


@dataclasses.dataclass(frozen=True)
class Pane:
    socket: str
    pane: str
    window: str
    tty: str
    pid: int  # 0 when tmux reports none
    dead: bool
    cwd: str


def parsed(socket: str, fields: list[str]) -> Pane:
    """The pane on *socket* that tmux described in *fields*, in the order `locate` asks for."""
    p, w, t, pid, dead, cwd = fields
    # tmux 3.8 reports an empty `pane_pid` for a dead pane; 3.6 keeps the pid the pane had.
    return Pane(socket, p, w, t, int(pid) if pid else 0, dead == "1", cwd)


def same(expected: Pane, current: Pane) -> bool:
    """Whether *current* is still the pane read earlier as *expected*."""
    if (current.pane, current.window) != (expected.pane, expected.window):
        return False

    # tmux may not say which process died in a dead pane. Its terminal then stands in for the
    # pid, as a best effort: a dead pane keeps its terminal, but tmux can give a respawned pane
    # the same terminal path again.
    if current.dead and not current.pid:
        return current.tty == expected.tty

    return current.pid == expected.pid


def run(socket: str, *args: str) -> str:
    result = window.server_command(socket, *args)
    if result.returncode:
        raise ValueError(f"tmux: {(result.stderr or result.stdout).strip()}")

    return result.stdout.rstrip("\n")


def locate(socket: str, tty: str) -> Pane:
    if not socket or not tty:
        raise ValueError("Restart needs a recorded tmux socket and terminal")

    rows = run(
        socket,
        "list-panes",
        "-a",
        "-F",
        "#{pane_id}\t#{window_id}\t#{pane_tty}\t#{pane_pid}\t#{pane_dead}\t#{pane_current_path}",
    )
    found = [line.split("\t", 5) for line in rows.splitlines() if line.split("\t")[2] == tty]
    if len(found) != 1:
        raise ValueError("The recorded terminal does not identify exactly one pane on its server")

    return parsed(socket, found[0])


def check(expected: Pane) -> Pane:
    current = by_id(expected.socket, expected.pane)
    if not same(expected, current):
        raise ValueError("The reserved pane changed; refusing to replace it")

    return current


def by_id(socket: str, pane_id: str) -> Pane:
    fields = run(
        socket,
        "display-message",
        "-p",
        "-t",
        pane_id,
        "#{pane_id}\t#{window_id}\t#{pane_tty}\t#{pane_pid}\t#{pane_dead}\t#{pane_current_path}",
    ).split("\t", 5)
    if len(fields) != 6 or fields[0] != pane_id:
        raise ValueError("The reserved pane no longer exists")

    return parsed(socket, fields)


def only_shell(left: Pane) -> bool:
    """Whether *left* is dead, or runs only the shell it started with."""
    if left.dead:
        return True

    root = process.inspect(left.pid)
    return (
        root is not None
        and process.on_tty(left.tty) == [root]
        and process.shell(root, launch_args.argv(root.pid))
    )


def exit_option(target: Pane) -> str:
    # Empty output means inheritance, distinct from a local value equal to its parent.
    return run(target.socket, "show-options", "-p", "-v", "-t", target.pane, "remain-on-exit")


def preserve(target: Pane) -> None:
    check(target)
    run(target.socket, "set-option", "-p", "-t", target.pane, "remain-on-exit", "on")


def restore(target: Pane, previous: str) -> None:
    check(target)
    run(
        target.socket,
        "set-option",
        "-p",
        *([] if previous else ["-u"]),
        "-t",
        target.pane,
        "remain-on-exit",
        *([previous] if previous else []),
    )


def _jobs(target: Pane, root: process.Identity) -> list[process.Identity]:
    """The processes on *target*'s terminal in the session *root* leads.

    tmux closes a dead pane's terminal, and another terminal may then get its device.
    """
    return [p for p in process.on_tty(target.tty) if process.session(p.pid) == root.pid]


def replace(
    target: Pane, root: process.Identity, cwd: str, line: str, environment: dict[str, str]
) -> Pane:
    current = check(target)
    deadline = time.monotonic() + 10
    remaining = _jobs(target, root)
    shell_root = process.shell(root, launch_args.argv(root.pid))
    expected = [root] if not current.dead and shell_root else []
    while remaining != expected and time.monotonic() < deadline:
        time.sleep(0.05)
        current = check(target)
        expected = [root] if not current.dead and shell_root else []
        remaining = _jobs(target, root)
    if remaining != expected:
        raise ValueError(
            "Unmanaged jobs remain on the terminal; refusing to respawn the pane: "
            f"{[(p.pid, p.executable) for p in remaining]} (dead={current.dead})"
        )

    if not current.dead and not process.same(root):
        raise ValueError("Original shell generation changed")

    if not current.dead and not process.shell(root, launch_args.argv(root.pid)):
        raise ValueError("Only the captured interactive shell can be replaced while alive")

    run(
        target.socket,
        "respawn-pane",
        *([] if current.dead else ["-k"]),
        "-t",
        target.pane,
        "-c",
        cwd,
        *(part for key, value in environment.items() for part in ("-e", f"{key}={value}")),
        line,
    )
    replacement = by_id(target.socket, target.pane)
    if replacement.window != target.window:
        raise ValueError("The reserved pane moved to another window during replacement")

    return replacement
