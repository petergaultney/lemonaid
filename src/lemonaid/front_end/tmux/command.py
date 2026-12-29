"""Runs a tmux command; callers outside `lemonaid/front_end/tmux/` go through this."""

import os
import subprocess
import sys
import typing as ty
from collections import abc

from ...harness import command_environment
from . import navigation

_STARTS_A_SERVER = frozenset(
    {"attach-session", "list-commands", "list-keys", "new-session", "start-server"}
)  # by the full names lemonaid runs them with


def literal(arg: str) -> str:
    """*arg* as tmux's command line passes it on. tmux reads an argument ending in `;` as the
    end of a command, even after `--`, and one ending in `\\;` as the argument with a `;`
    in place of that pair, looking at one backslash only, so escaping a final `;` keeps
    every argument as it was."""
    return arg[:-1] + "\\;" if arg.endswith(";") else arg


def _refusal() -> str:
    """Why this process must not start a tmux server, or ""."""
    return command_environment.refusal(os.environ, "a tmux server")


def _environment() -> dict[str, str]:
    """A command that starts the server gives every pane what it has."""
    return command_environment.without(os.environ)


def _must_not_start(args: abc.Iterable[str]) -> bool:
    return not _STARTS_A_SERVER.isdisjoint(args) and bool(_refusal())


def _argv(args: abc.Sequence[str], socket: str | None) -> list[str]:
    """With `-N`, tmux starts no server. Before 3.2 it has no such option and fails instead, so
    only a command that could start one gets it."""
    return [
        *navigation.server_args(socket),
        *(["-N"] if _must_not_start(args) else []),
        *args,
    ]


def _reached_no_server(stderr: str) -> bool:
    return any(
        said in stderr
        for said in (
            "error connecting to",
            "no server running on",
            "server exited",  # while it answered
            "usage: tmux",  # it has no -N
        )
    )


def run(
    args: abc.Sequence[str],
    socket: str | None = None,
    *,
    check: bool = False,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `tmux *args` (against *socket* when given) with captured text output."""
    guarded = _must_not_start(args)
    result = subprocess.run(
        _argv(args, socket),
        capture_output=True,
        text=True,
        check=check and not guarded,
        timeout=timeout,
        env=_environment(),
    )
    if guarded and result.returncode and _reached_no_server(result.stderr):
        result.stderr = f"{result.stderr.strip()} ({_refusal()})"
    if guarded and check:
        result.check_returncode()
    return result


def _on_this_terminal(
    args: abc.Sequence[str], socket: str | None = None, timeout: float | None = None
) -> int:
    """Run `tmux *args` with this terminal; its exit status."""
    status = subprocess.run(_argv(args, socket), timeout=timeout, env=_environment()).returncode
    if status and (why := _refusal()):
        print(f"If no tmux server runs: {why}", file=sys.stderr)
    return status


def attach(target: str, socket: str | None = None, *, timeout: float | None = None) -> None:
    """Attach this terminal to *target* until it detaches."""
    args = ["attach-session", "-t", target]
    if status := _on_this_terminal(args, socket, timeout):
        raise subprocess.CalledProcessError(status, args)


def become(args: abc.Sequence[str]) -> ty.NoReturn:
    """Give this terminal to `tmux *args` in place of this process, which stays only where tmux
    must not start a server, to say why it didn't."""
    if _must_not_start(args):
        sys.exit(_on_this_terminal(args))

    os.execvpe("tmux", ["tmux", *args], _environment())
