"""Which terminals each lemon's own process runs on.

A row records a tty, and ttys are reused, so a harness on that tty may be some
other lemon. The process says whose it is: a Claude process lists its session
in `~/.claude/sessions/<pid>.json`, and a Codex process runs the thread its hooks
reported (`harness/codex/processes.py`).
"""

from collections import abc

from ..harness import programs
from ..inbox import db

Owners = abc.Mapping[str, set[str]]  # a session or thread id, and the ttys running it


def running(harnesses: abc.Container[str] | None = None) -> dict[str, set[str]] | None:
    """The ttys each running lemon of *harnesses* (None for all) is on, or None if `ps`
    couldn't say."""
    found: dict[str, set[str]] = {}
    for program in programs.every():
        by_session = program.ttys() if harnesses is None or program.name in harnesses else {}
        if by_session is None:
            return None

        for session, ttys in by_session.items():
            found.setdefault(session, set()).update(ttys)
    return found


def owner(row: db.Notification, owners: Owners) -> str:
    """The id *owners* would know *row*'s lemon by."""
    return programs.of(row.channel).session(row, owners)


def ttys(row: db.Notification, owners: Owners) -> set[str]:
    """The ttys *row*'s lemon runs on, from *owners*."""
    return set(owners.get(owner(row, owners), set()))


def on_recorded_tty(row: db.Notification, owners: Owners | None) -> bool | None:
    """Whether *row*'s own lemon runs on the tty the row records, from *owners* (as `running`
    returns them); None when *owners* is None, the row records no tty, or another lemon
    shares it (one suspended with ^Z behind the other), since then input could reach either."""
    tty = row.metadata.get("tty")
    if owners is None or not tty:
        return None

    mine = owner(row, owners)
    holders = {o for o, held in owners.items() if tty in held}
    if mine in holders:
        return True if holders == {mine} else None

    return False
