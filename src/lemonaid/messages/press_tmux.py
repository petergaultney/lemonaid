"""Press keys in a lemon's pane through tmux, one at a time, so a dialog redraws between them."""

import time
from collections import abc

from ..front_end import interface
from ..harness import programs
from ..harness.program import Program
from ..inbox import db
from . import autoresume_tmux

_TRUST_SECONDS = 3.0  # how long a full check covers the keys after it
_trusted: dict[str, tuple[str, float]] = {}  # channel -> (pane, when it was checked)
Holds = abc.Callable[[str, str], bool | None]  # `Program.holds`


def _foreground(row: db.Notification, holds: Holds) -> bool:
    """Whether *row*'s own process holds its recorded tty's foreground now, which `ps` on that
    one process says in a few milliseconds."""
    session = str(row.metadata.get("session_id") or row.channel.partition(":")[2])
    tty = str(row.metadata.get("tty") or "")
    return bool(tty) and holds(session, tty) is True


def _typable(row: db.Notification, program: Program) -> tuple[str, str]:
    """`autoresume_tmux.typable` and, where its harness can be asked, that its process holds the
    terminal's foreground. The full check is skipped for a pane it vouched for a moment ago,
    since it lists every process, which takes longer than the rest of a key press."""
    trusted = _trusted.get(row.channel)
    if (
        trusted
        and time.monotonic() - trusted[1] < _TRUST_SECONDS
        and autoresume_tmux.pane_of(row) == trusted[0]
        and program.holds
        and _foreground(row, program.holds)
    ):
        return trusted[0], ""

    pane, why = autoresume_tmux.typable(row)
    if not why and program.holds and not _foreground(row, program.holds):
        pane, why = "", f"its {program.name.title()} process doesn't hold the terminal's foreground"
    if why:
        _trusted.pop(row.channel, None)
    else:
        _trusted[row.channel] = (pane, time.monotonic())
    return pane, why


def press(row: db.Notification, presses: abc.Sequence[interface.Press]) -> str:
    pane, why = _typable(row, programs.of(row.channel))
    if why:
        return why

    for each in presses:
        sent = (
            autoresume_tmux.type_text(row, pane, each.keys)
            if each.text
            else autoresume_tmux.press(row, pane, each.keys)
        )
        if not sent:
            return f"could not type into pane {pane}"

    return ""
