"""Which terminal workspace a process runs in, so a command reaches the editor beside it: a
tmux session, or a WezTerm workspace. cmux records no workspace, so nothing is near it."""

import dataclasses
import json
import os
import subprocess
import typing as ty

_TIMEOUT_SECONDS: ty.Final = 2.0


@dataclasses.dataclass(frozen=True)
class Location:
    front_end: str  # "tmux", "wezterm", "cmux", or "plain" outside all of them
    instance: str = ""  # the tmux server's or WezTerm GUI's socket
    workspace: str = ""  # tmux session or WezTerm workspace: what "near me" means
    slot: str = ""
    pane: str = ""
    tty: str = ""


def here() -> Location:
    """Where the calling process runs. tmux comes first, since tmux run inside cmux or
    WezTerm is navigated by tmux."""
    if os.environ.get("TMUX"):
        socket = os.environ["TMUX"].split(",")[0]
        return Location("tmux", socket, _tmux_session() or "", pane=os.environ.get("TMUX_PANE", ""))
    if pane := os.environ.get("WEZTERM_PANE", ""):
        socket = os.environ.get("WEZTERM_UNIX_SOCKET", "")
        return Location("wezterm", socket, _wezterm_workspace(pane), pane=pane)
    if surface := os.environ.get("CMUX_SURFACE_ID"):
        return Location("cmux", pane=surface)
    return Location("plain")


def near(one: Location, other: Location) -> bool:
    """Whether two locations share a workspace on the same instance of the same front end."""
    return bool(one.workspace) and (one.front_end, one.instance, one.workspace) == (
        other.front_end,
        other.instance,
        other.workspace,
    )


def _output(command: list[str]) -> str | None:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=True, timeout=_TIMEOUT_SECONDS
        )
    except (subprocess.SubprocessError, OSError):
        return None
    return result.stdout


def _tmux_session() -> str | None:
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        return None
    found = _output(["tmux", "display-message", "-t", pane, "-p", "#{session_name}"])
    return found.strip() if found else None


def _wezterm_workspace(pane: str) -> str:
    listed = _output(["wezterm", "cli", "list", "--format", "json"])
    if not pane.isdigit() or listed is None:
        return ""
    try:
        panes = json.loads(listed)
    except json.JSONDecodeError:
        return ""
    found = next((p for p in panes if p.get("pane_id") == int(pane)), None)
    return str(found.get("workspace") or "") if found else ""


def bring_forward(where: Location, caller: Location) -> bool:
    """Show the terminal pane *where* names in the caller's terminal: switch the caller's
    tmux client to its session, window and pane, or activate the WezTerm pane. Only within
    the caller's own tmux server or WezTerm instance: a command aimed at another server
    would move a client the person isn't looking at. The caller must run in a pane too, and
    name its server: tmux picks the client to switch from the caller's pane, so a caller
    with none (a `run-shell` job) could move anyone's. False when there's no pane to go to,
    it's on another server, or the terminal refused."""
    same_instance = (where.front_end, where.instance) == (caller.front_end, caller.instance)
    known = bool(where.pane and caller.pane and caller.instance)
    if not (known and caller.front_end in ("tmux", "wezterm") and same_instance):
        return False
    if where.front_end == "tmux":
        steps = [
            ["tmux", "switch-client", "-t", where.pane],
            ["tmux", "select-window", "-t", where.pane],
            ["tmux", "select-pane", "-t", where.pane],
        ]
        return all(_output(step) is not None for step in steps)
    return _output(["wezterm", "cli", "activate-pane", "--pane-id", where.pane]) is not None
