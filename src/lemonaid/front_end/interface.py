"""What lemonaid asks of a front end: the terminal a lemon runs in.

An operation a front end can't do is None, and its caller says so rather than
guessing. A new front end fills in both records; nothing else learns its name.

The two records follow the import order: a `Terminal` only looks at terminals,
so `handlers`, which much of lemonaid imports, can use it. A `FrontEnd` also
starts harnesses, which needs `launch`, and `launch` imports `handlers`.
"""

import argparse
import dataclasses
import typing as ty
from collections import abc
from pathlib import Path

from ..config import Config
from ..inbox import db
from ..restore import run

Metadata = dict[str, ty.Any]
Revive = abc.Callable[[db.Notification, Config, str], str]  # with the text to send; why not, or ""


class File(ty.Protocol):
    """A file attached to a message a person typed."""

    @property
    def name(self) -> str: ...

    @property
    def mime(self) -> str: ...

    @property
    def path(self) -> Path: ...

    def sent(self, key: str, position: int) -> None:
        """Note that the file goes out as the *position*th of the send *key* names."""

    def lent(self) -> None:
        """Note that the lemon was told the file's place, to open it there."""


Typed = abc.Callable[[db.Notification, Config, str, abc.Sequence[File], str], str]
"""Takes the text, the files, and the text that names the files' folder; why not, or ""."""


class Press(ty.NamedTuple):
    """One key, as tmux names it ("Enter", "Down", "3"), or with *text*, text typed as it is."""

    keys: str
    text: bool = False


class Start(ty.Protocol):
    """Resume a lemon whose harness exited, on the text to send: why not, or "".

    *held* is the pane that this resume's own session recreation left for the lemon, or
    "". Only tmux recreates a session, so the other front ends ignore it.
    """

    def __call__(self, row: db.Notification, config: Config, text: str, held: str = "") -> str: ...


@dataclasses.dataclass(frozen=True)
class Terminal:
    name: str  # as inbox rows record it in `switch_source`
    workspace_key: str  # the metadata key recording its workspace; "" when it has none
    here: abc.Callable[[], bool]  # whether the caller runs in it
    show: abc.Callable[[Metadata, Config, abc.Callable[[str], None] | None], bool]
    """Bring a lemon to the front, resuming it if its pane is gone; a front end that
    resumes calls the callback with the new tty."""
    exists: abc.Callable[[str, str | None, float | None], bool | None]
    """Whether the pane on a tty (on an instance, recorded at a time) is still there;
    None when that can't be told."""
    lost: abc.Callable[[abc.Sequence[Metadata]], list[bool | None]] = lambda rows: (
        [None] * len(rows)
    )
    """For each recorded location, whether the terminal instance it was in has gone away
    (a server that died or was replaced), False if it still runs, None if that can't be told.
    A pane closed on a running instance is not lost."""


@dataclasses.dataclass(frozen=True)
class Relocation:
    """How a front end moves a lemon into another workspace. Each takes the instance
    (server or socket) the lemon runs on."""

    workspace: abc.Callable[[str, Path, str, Config], str]
    """The workspace to join or create for (directory, place key); raises ValueError."""
    prepare: abc.Callable[[str, str, str, str, Config], None]
    """Before the stop, given (old tty, workspace, directory): make the workspace."""
    location: abc.Callable[[str, str], Metadata]
    """The recorded location of the new terminal on a tty."""
    leave: abc.Callable[[str, str, str, Config], str]
    """After the start, given (old tty, workspace): tidy the old terminal, saying how."""


@dataclasses.dataclass(frozen=True)
class Opened:
    """A pane a front end opened for a command."""

    where: str  # for people: "tmux window work:5"
    instance: str  # the tmux server's or WezTerm GUI's socket, as `location` records it
    pane: str  # tmux pane ID or WezTerm pane ID


@dataclasses.dataclass(frozen=True)
class FrontEnd:
    terminal: Terminal
    open_beside: abc.Callable[[argparse.Namespace, Config], tuple[dict, str]]
    """`lemon start` with no target: the caller's neighbor, as (JSON result, error)."""
    start: Start | None  # resume a lemon whose harness exited, where it was
    prompt: Revive | None  # type into a lemon idle at its prompt
    reach: abc.Callable[[db.Notification], str] | None = None
    """Why text can't be delivered to a lemon now, or "". None: the reason its harness recorded
    on the row, if it did (`reach.why_not`)."""
    typed: Typed | None = None
    """Deliver what a person typed, with any files, where that differs from `prompt` (which
    mail wake-ups also use). None: `prompt`, with the files' paths in the text."""
    draft: abc.Callable[[db.Notification], str | None] | None = None
    """The text left typed in a lemon's composer, "" when it is empty, None when unreadable."""
    clear_draft: abc.Callable[[db.Notification], str] | None = None  # why it couldn't, or ""
    restore: abc.Callable[[bool], run.Terminal] | None = None
    """Bring back lemons lost when this terminal went away, in the places they had; with
    False, never by starting the terminal itself."""
    relocation: Relocation | None = None  # None: a moved lemon's old tab stays open
    popup: abc.Callable[[abc.Sequence[str], str], int | None] | None = None
    """Run a command, given (argv, title), in a window over the caller's view, wait for it to
    close, and return its exit status, or None when the window never ran it. It blocks, so a
    UI calls it from a worker. None where the caller runs the command in its own terminal."""
    previews: bool = True  # whether `lemon start --dry-run` can show the line it would type
    rename_workspace: abc.Callable[[str, str], str] | None = None
    """Rename a workspace, given (old, new) names; why it couldn't, or "". None where a
    workspace's name isn't lemonaid's to change."""
    interrupt: abc.Callable[[db.Notification], str] | None = None
    """Stop the turn a lemon is in, as its user's stop key does; why it couldn't, or ""."""
    run_beside: (
        abc.Callable[[Metadata, abc.Sequence[str], Path], tuple[Opened | None, str]] | None
    ) = None
    """Run a command, given (a lemon's metadata, argv, directory), in a new window or tab of the
    workspace the lemon runs in, without bringing it forward where the terminal allows; the
    pane, or None and why not. No shell runs the command."""
    focus: abc.Callable[[str, str], str] | None = None
    """Bring a pane, given (instance, pane), to the front of the caller's own terminal; why it
    couldn't, or "". Only on the caller's own instance: a pane ID means nothing on another,
    and a client the caller isn't looking at must not move."""
    screen: abc.Callable[[db.Notification], str | None] | None = None
    """What a lemon's terminal shows now, styled, or None when it can't be read."""
    press: abc.Callable[[db.Notification, abc.Sequence[Press]], str] | None = None
    """Press keys in a lemon's terminal, whatever it shows; why it couldn't, or "". The caller
    reads `screen` first, since nothing here checks what the keys go into."""
