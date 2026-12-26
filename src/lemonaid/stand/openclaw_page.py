"""What an OpenClaw lemon's page shows."""

from .. import conversation, slash
from ..harness.openclaw import failures, sessions
from ..inbox import db
from .harness_page import LIMIT, HarnessPage

_TIMEOUT = 20.0


def _named(session_key: str) -> str:
    """The name of the lemon on another OpenClaw session."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, sessions.channel(session_key), unread_only=False)
    return (row.name if row else "") or "the session that started it"


def _key(row: db.Notification) -> str:
    return sessions.session_key(row.channel)


def _commands(at: str) -> list[slash.entry.Command]:
    return slash.openclaw.read(at, sessions.cli(), _TIMEOUT)


def _mark(row: db.Notification) -> str:
    failed = failures.read(_key(row))
    return (
        f"{conversation.openclaw.mark(_key(row), sessions.cli())}"
        f":{failed[-1].at_ms if failed else 0}"
    )


def _conversation(row: db.Notification) -> list[conversation.entry.Entry]:
    return conversation.openclaw.read(_key(row), sessions.cli(), LIMIT, _named)


def _current(
    row: db.Notification, entries: list[conversation.entry.Entry]
) -> list[conversation.entry.Entry]:
    return conversation.openclaw.with_failures(entries, _key(row))


PAGE = HarnessPage(
    "openclaw",
    _commands,
    commands_kept_by=_key,
    conversation=_conversation,
    mark=_mark,
    current=_current,
)
