"""What starting a harness in a terminal takes of it."""

import dataclasses
import typing as ty
from collections import abc
from pathlib import Path

from ..config import PlaceRoot
from .model_choice import Setting


class Line(ty.NamedTuple):
    """A command line that starts a harness, taken apart without changing its quoting."""

    text: str
    program: str  # as the line spells it, quotes included
    rest: str


class Setup(ty.NamedTuple):
    """What a launch gives the lemon besides its prompt; a harness ignores what it can't take."""

    directory: Path
    title: str
    docs_flags: abc.Sequence[str]
    writable: abc.Sequence[Path]  # what a sandbox must let it write


def _never(program: str, directory: Path) -> bool:
    return False


def _as_typed(line: Line, setup: Setup) -> str:
    return line.text


def _claimable(line: str) -> str:
    return ""


def _already(argv: abc.Sequence[str]) -> list[str]:
    return list(argv)


def _no_question(directory: Path, root: PlaceRoot | None) -> bool:
    return False


def _no_record(directory: Path) -> None:
    return None


@dataclasses.dataclass(frozen=True)
class SharedServer:
    """A server of the harness's that can run its sessions, whichever terminal shows them.

    A harness with one also sets `ResumeLine.server_flag`, which puts a resumed session on it.

    Each function raises ValueError when the server can't be reached or refuses. A *line* here
    is one that `address` finds a server in."""

    default_address: str
    handoff_refused: str
    """Why a handoff can't start its new lemon there."""
    address: abc.Callable[[str], str]
    """The server a command line runs its session on, "" for none."""
    bind: abc.Callable[[str, abc.Sequence[Path], Path, str, str, bool], str]
    """The line that shows a session created on the server for (line, writable roots, directory,
    name, launch token, tracked)."""
    load: abc.Callable[[str, abc.Sequence[Path], Path], None]
    """Load the session a line resumes, with (line, writable roots, directory), before its
    terminal does."""
    released: abc.Callable[[str, str], None]
    """Return once the server a line names no longer holds a channel's session."""
    require_trust: abc.Callable[[str, Path, bool], None]
    """Raise ValueError if a terminal resuming a line in a directory might stop at a trust
    prompt, unless the user said they would answer it."""


@dataclasses.dataclass(frozen=True)
class HarnessLaunch:
    name: str
    runs: abc.Callable[[str, Path], bool] = _never
    """Whether a program, run in a directory, is the harness, or a script that becomes it."""
    set_up: abc.Callable[[Line, Setup], str] = _as_typed
    """The line that starts it unattended, with what the launch gives it."""
    prompt_separator: str = ""
    """What goes before a prompt, so it is never read as a flag's value."""
    unclaimable: abc.Callable[[str], str] = _claimable
    """Why a brief waiting on a window can't reach the lemon a line starts, or ""."""
    dedicated: abc.Callable[[abc.Sequence[str]], list[str]] = _already
    """A resume argv whose session can be matched to its terminal."""
    needs_trust: abc.Callable[[Path, PlaceRoot | None], bool] = _no_question
    """Whether `grant_trust` must run before it starts in a directory of a places root. Raises
    ValueError if it would stop at its trust prompt and the root doesn't let lemonaid answer."""
    grant_trust: abc.Callable[[Path], None] = _no_record
    model: Setting | None = None
    effort: Setting | None = None
    server: SharedServer | None = None
