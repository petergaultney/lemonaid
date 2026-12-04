"""A command in a new tmux window beside a lemon's, and bringing a pane forward."""

import os
import subprocess
from collections import abc
from pathlib import Path

from .. import interface
from . import clients, jump_target, navigation
from .command import run

_TIMEOUT_SECONDS = 5


def _direct(command: abc.Sequence[str]) -> list[str]:
    """tmux runs a single argument with the shell and several directly, so a lone one is
    given `env` to run it."""
    return list(command) if len(command) > 1 else ["env", *command]


def _literal(arg: str) -> str:
    """*arg* as tmux's command line passes it on. tmux reads an argument ending in `;` as the
    end of a command, even after `--`, and one ending in `\\;` as the argument with a `;`
    in place of that pair, looking at one backslash only, so escaping a final `;` keeps
    every argument as it was."""
    return arg[:-1] + "\\;" if arg.endswith(";") else arg


def run_beside(
    metadata: interface.Metadata, command: abc.Sequence[str], directory: Path
) -> tuple[interface.Opened | None, str]:
    """A new window right after the lemon's own, in the same session, left in the background."""
    socket = metadata.get("tmux_socket") or None
    try:
        panes = run(jump_target.QUERY, socket, check=True, timeout=_TIMEOUT_SECONDS).stdout
        lemon_pane = jump_target.resolve(metadata, panes)
        lemon_window = run(
            ["display-message", "-p", "-t", lemon_pane, "#{window_id}"],
            socket,
            check=True,
            timeout=_TIMEOUT_SECONDS,
        ).stdout.strip()
    except LookupError as error:
        return None, f"Can't find the lemon's tmux pane: {error}"
    except (OSError, subprocess.SubprocessError):
        return None, "Can't reach the lemon's tmux server"

    # A window linked into several sessions resolves through any of them; the session the
    # pane lookup verified (its id is the recorded order's last element) is the lemon's.
    lemon_session = f"${metadata['tmux_session_order'][2]}"
    opened = run(
        [
            *("new-window", "-d", "-a", "-t", f"{lemon_session}:{lemon_window}"),
            *("-c", _literal(str(directory).replace("#", "##"))),  # tmux expands formats here
            *("-P", "-F", "#{pane_id}\t#{session_name}:#{window_index}"),
            *("--", *(_literal(arg) for arg in _direct(command))),
        ],
        socket,
        timeout=_TIMEOUT_SECONDS,
    )
    pane, _, window = opened.stdout.strip().partition("\t")
    if opened.returncode != 0 or not window:
        return None, f"Could not open a tmux window beside {lemon_pane}: {opened.stderr.strip()}"

    return interface.Opened(f"tmux window {window}", socket or "", pane), ""


def focus(instance: str, pane: str) -> str:
    """Switch the tmux client showing the caller's pane to *pane*. The caller must run in a pane
    of that server, and exactly one terminal client must show a session holding it: a client
    the caller isn't looking at must not move."""
    caller_pane = os.environ.get("TMUX_PANE", "")
    if not (caller_pane and navigation.current_socket() == instance):
        return "you aren't in a pane of that tmux server"

    def query(*args: str) -> str:
        return run(args, instance, check=True, timeout=_TIMEOUT_SECONDS).stdout

    try:
        client = clients.choose(query, "", caller_pane)
        navigation.remember_for_back()
        query("switch-client", "-c", client, "-t", pane)
    except LookupError as error:
        return f"no single tmux client shows your pane: {error}"
    except (OSError, subprocess.SubprocessError):
        return f"tmux would not switch to {pane}"

    return ""
