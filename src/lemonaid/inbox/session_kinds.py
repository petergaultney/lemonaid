"""The harnesses whose sessions the inbox can ask about."""

from . import claude_sessions, codex_sessions
from .harness_sessions import HarnessSessions


def every() -> tuple[HarnessSessions, ...]:
    return claude_sessions.SESSIONS, codex_sessions.SESSIONS
