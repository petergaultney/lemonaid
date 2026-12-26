"""What a push scout takes of a Claude session."""

import functools

from ..harness.claude import session_socket
from ..inbox import db
from . import own_edits, push_path, push_scout, scout_roster, wait_state
from .harness_scout import HarnessScout, Reach, Status


def _reach(registration: scout_roster.Registration) -> Reach | str:
    session = push_scout.session(registration.channel.removeprefix("claude:"), wait=30)
    if problem := push_scout.problem(session):
        return problem

    assert session is not None  # problem() names a missing session
    return Reach(
        push_scout.to_session(session),
        functools.partial(push_scout.serving, session),
        own_edits.claude_writer(session.session_id),
        ((session_socket.claude_dir() / "sessions" / f"{session.pid}.json",), (session.pid,)),
        logged=lambda lemon_id, stopping: push_scout.logged(lemon_id, session, stopping),
        announce=lambda: push_scout.announce(session),
    )


def _start(session: str, lemon_id: str, cwd: str) -> int:
    return push_scout.start(session, lemon_id)


def _ensure(session: str, lemon_id: str, cwd: str) -> bool:
    return push_scout.ensure(session, lemon_id)


def _at_start(session: str, lemon_id: str) -> bool:
    # The session normally lists its socket before this hook runs; allow a moment in case it lags.
    return push_scout.ensure(session, lemon_id, grace=3, wait=2) and push_scout.running(
        lemon_id, session
    )


def _at_stop(session: str, lemon_id: str, cwd: str, grace: float) -> bool:
    return push_scout.ensure(session, lemon_id, max(grace, 3))


def _not_pushing(session: str, lemon_id: str) -> str:
    return push_scout.not_pushing(session, lemon_id)


def _subscribed(row: db.Notification, lemon_id: str) -> bool:
    """A scout can outlive the terminal, so one that runs is not enough: the resumed session
    must take what it pushes."""
    session = str(row.metadata.get("session_id") or "")
    if not session:
        return wait_state.is_armed(lemon_id)

    push_scout.ensure(session, lemon_id)
    found = push_path.gather(lemon_id, session)
    return found.scout and not push_path.path_of(found).loud


def _status(session: str, lemon_id: str) -> Status:
    found = push_path.gather(lemon_id, session)
    return Status(push_path.status_line(found), push_path.path_of(found).loud)


def _why_not(session: str) -> str:
    return push_scout.problem(push_scout.session(session))


SCOUT = HarnessScout(
    "claude",
    "Run `lemonaid watch --self --push`, which starts lemonaid's push scout and returns; "
    "only if it prints `not started`, start `lemonaid watch --self` as a background Bash task "
    "(run_in_background, timeout: 2147483647).",
    _reach,
    _start,
    ensure=_ensure,
    at_start=_at_start,
    at_stop=_at_stop,
    not_pushing=_not_pushing,
    subscribed=_subscribed,
    status=_status,
    why_not=_why_not,
)
