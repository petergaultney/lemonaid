"""What running a lemon's push scout takes of its harness."""

import contextlib
import dataclasses
import typing as ty
from collections import abc
from pathlib import Path

from ..inbox import db
from . import delivery, scout_roster, turns, wait_state


def _unlogged(
    lemon_id: str, stopping: abc.Callable[[], bool]
) -> contextlib.AbstractContextManager[None]:
    return contextlib.nullcontext()


class Reach(ty.NamedTuple):
    """How a running scout gets to its lemon's session."""

    output: delivery.Deliver
    alive: abc.Callable[[], bool]
    writer: str
    sources: tuple[tuple[Path, ...], tuple[int, ...]] = ((), ())  # whose changes wake the scout
    latest_turn: turns.Turns | None = None  # holds batches while the lemon is mid-turn
    edits_by_turn: bool = False  # no hook records its own edits, so its turns' changes count
    logged: abc.Callable[[str, abc.Callable[[], bool]], contextlib.AbstractContextManager[None]] = (
        _unlogged
    )
    """Wraps the scout's run, given the Lemon-ID and whether it was told to stop."""
    announce: abc.Callable[[], None] = lambda: None
    """Tells the lemon its scout is delivering."""


class Status(ty.NamedTuple):
    line: str
    loud: bool = False  # batches may never be read, so it comes first


@dataclasses.dataclass(frozen=True)
class HarnessScout:
    """A *session* here is what follows the harness's name in a channel. From a hook it is the
    whole session ID, even where the channel shortens it."""

    name: str
    arm: str
    """How a lemon with no watcher starts one, as an instruction to it."""
    reach: abc.Callable[[scout_roster.Registration], Reach | str]
    """How to deliver to a registered lemon, or why it can't be."""
    start: abc.Callable[[str, str, str], int]
    """`watch --self --push` for (session, Lemon-ID, cwd): the exit code, after saying what
    now runs."""
    ensure: abc.Callable[[str, str, str], bool] = lambda session, lemon_id, cwd: False
    """Whether a watcher runs for (session, Lemon-ID, cwd), starting a scout if none does."""
    at_start: abc.Callable[[str, str], bool] = lambda session, lemon_id: False
    """`ensure` from a session's first hook: whether a scout, not another watcher, runs."""
    at_stop: abc.Callable[[str, str, str, float], bool] = lambda session, lemon_id, cwd, grace: (
        False
    )
    """`ensure` from the Stop hook, allowing *grace* seconds for a scout to start."""
    not_pushing: abc.Callable[[str, str], str] = lambda session, lemon_id: ""
    """What to tell a lemon that nothing is pushed to, or ""."""
    subscribed: abc.Callable[[db.Notification, str], bool] = lambda row, lemon_id: (
        wait_state.is_armed(lemon_id)
    )
    """Whether a restored lemon's events reach it without a prompt, starting its scout if none
    runs."""
    status: abc.Callable[[str, str], Status | None] = lambda session, lemon_id: None
    """How batches reach the lemon, for `watch --self --status`."""
    why_not: abc.Callable[[str], str] = lambda session: ""
    """Why a scout can't push into a session, or "" when only the log can say."""
    mail_by_service: bool = False
    """The delivery service queues its messages, so `tell` starts that and not a scout."""
    needs_waiter: bool = True
    """A lemon whose brief subscribes to nothing still needs a waiter for its mailbox."""
    restartable: bool = True
    """`lemonaid watch restart` can bring its scout back."""
    reaches_at_once: bool = False
    """`reach` never waits for a session to start, so it can hold one of the host's slots."""
    retries: bool = False
    """A `reach` that failed may work later, so its registration is kept."""
