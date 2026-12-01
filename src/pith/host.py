"""What pith asks lemonaid, through lemonaid's own commands: pith imports nothing from it.
`PITH_LEMONAID` names the command (tests point it at a fake); else `lemonaid` on PATH."""

import json
import os
import pathlib
import re
import subprocess
import typing as ty
from collections import abc

from . import location

_TIMEOUT_SECONDS: ty.Final = 30.0


class Unavailable(OSError):
    """lemonaid isn't installed, or a command failed."""


def _lemonaid(*args: str, holding: int | None = None) -> str:
    """Run a lemonaid command. *holding* is a file descriptor the command inherits, such as
    a lock's, so the lock stays held until the command ends even if we don't."""
    command = [os.environ.get("PITH_LEMONAID") or "lemonaid", *args]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            pass_fds=() if holding is None else (holding,),
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise Unavailable(f"{' '.join(command[:3])}: {error}") from error
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        raise Unavailable(f"{' '.join(command[:3])}: {said or f'exit {done.returncode}'}")
    return done.stdout


def own_channel() -> str:
    """The calling lemon's inbox channel, or "" when it has none (a person, or no brief)."""
    try:
        found = json.loads(_lemonaid("brief", "id", "--self", "--json"))
    except (Unavailable, json.JSONDecodeError):
        return ""
    channel = found.get("channel") if isinstance(found, dict) else None
    return channel if isinstance(channel, str) else ""


def signature(doc: pathlib.Path) -> str:
    """The name the calling lemon's own doc waiter counts as its own for *doc*."""
    return _lemonaid("watch", "doc", "--signature", str(doc)).strip()


def show_row(
    channel: str,
    message: str,
    name: str,
    under: str,
    path: pathlib.Path,
    comments: abc.Sequence[str],
    versions: abc.Sequence[str],
    holding: int | None = None,
) -> int | None:
    """Add or update the inbox row on *channel*, drawn under the lemon *under*, unread; its
    id, which stays the same for the channel. *comments* are the ids of the replies it
    shows, and *versions* tell those replies apart from later ones with the same id; both
    go in its metadata, so we can tell later which replies the person dismissed."""
    metadata = {
        "opener": "editor",
        "path": str(path),
        "open_uri": path.as_uri(),
        "comments": list(comments),  # for whoever reads the row: the comment ids to look for
        "replies": list(versions),  # what pith compares, when it reads the row back
    }
    said = _lemonaid(
        "inbox", "add", channel, message, "-n", name,
        "--under", under, "--hide-when-read", "--metadata", json.dumps(metadata),
        holding=holding,
    )  # fmt: skip
    found = re.search(r"Added notification (\d+)", said)
    return int(found[1]) if found else None


def row(row_id: int) -> dict[str, ty.Any] | None:
    """The inbox row *row_id* as lemonaid has it now (`status`, `name`, `message`), read in
    one step, or None once it is gone."""
    found = json.loads(_lemonaid("inbox", "get", str(row_id), "--json"))
    return found if isinstance(found, dict) and "status" in found else None


def read_row(channel: str, holding: int | None = None) -> None:
    """Mark the row on *channel* read; a row that was never shown is fine."""
    try:
        _lemonaid("inbox", "read", "--channel", channel, holding=holding)
    except Unavailable as error:
        if "No notification" not in str(error):
            raise


def lemon_location(lemon: str) -> location.Location | None:
    """Where lemonaid recorded that *lemon* (its channel) runs, or None when it can't say."""
    try:
        found = json.loads(_lemonaid("lemon", "where", lemon, "--json"))
    except (Unavailable, json.JSONDecodeError):
        return None
    if not isinstance(found, dict):
        return None

    def text(field: str) -> str:
        return str(found.get(field) or "")

    return location.Location(
        text("front_end"),
        text("instance"),
        text("workspace"),
        text("slot"),
        text("pane"),
        text("tty"),
    )


def open_beside(lemon: str, command: abc.Sequence[str], focus: bool) -> None:
    """Run *command* in a new window or tab of the terminal workspace *lemon* runs in, and with
    *focus* bring it forward in the caller's terminal, where lemonaid can."""
    _lemonaid("lemon", "open-beside", lemon, *(["--focus"] if focus else []), "--", *command)


def bring_forward(where: location.Location) -> None:
    """Show the pane *where* names in the caller's terminal. lemonaid refuses one on another tmux
    server or WezTerm instance than the caller's."""
    _lemonaid("go", "--pane", where.pane, "--instance", where.instance)
