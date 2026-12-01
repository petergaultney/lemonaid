"""A command in a new WezTerm tab beside a lemon's pane, and bringing a pane forward."""

from collections import abc
from pathlib import Path

from .. import interface, location
from . import client, navigation, spawn


def run_beside(
    metadata: interface.Metadata, command: abc.Sequence[str], directory: Path
) -> tuple[interface.Opened | None, str]:
    """A new tab in the lemon's window, so in its workspace. WezTerm makes a new tab its
    window's active one, so this one isn't in the background there."""
    lemon = location.of(metadata, "wezterm")
    if not lemon.instance:  # a pane ID means nothing without its instance
        return None, "No WezTerm instance is recorded for the lemon"

    socket = lemon.instance
    workspace = spawn.workspace_of(lemon.pane, socket) if lemon.pane else ""
    if not workspace:
        return None, "Can't find the lemon's WezTerm pane"

    opened = client.run(
        ["spawn", "--pane-id", lemon.pane, "--cwd", str(directory), "--", *command], socket
    )
    pane = opened.stdout.strip()
    if opened.returncode != 0 or not pane.isdigit():
        return (
            None,
            f"Could not open a WezTerm tab beside pane {lemon.pane}: {opened.stderr.strip()}",
        )

    return interface.Opened(
        f"WezTerm pane {pane} in workspace {workspace}", lemon.instance, pane
    ), ""


def focus(instance: str, pane: str) -> str:
    """Ask the caller's WezTerm window to switch to *pane*'s workspace and pane, through the
    user variable lemonaid's WezTerm config handles (`docs/wezterm.md`). The caller must run
    in that instance. Success means the request was sent: without that handler WezTerm
    ignores it, and the handler doesn't raise another GUI window showing the pane."""
    caller_pane, caller_socket = spawn.own_pane()
    if not (caller_pane and caller_socket and caller_socket == instance):
        return "you aren't in a pane of that WezTerm instance"

    workspace = spawn.workspace_of(pane, caller_socket)
    if not workspace or not pane.isdigit():
        return f"WezTerm has no pane {pane}"

    shown = navigation.switch_to_pane(workspace, int(pane))
    return "" if shown else "could not write to this terminal"
