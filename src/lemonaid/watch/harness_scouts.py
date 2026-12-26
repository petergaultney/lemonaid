"""Which harness's push scout serves a lemon."""

from . import claude_scout, codex_scout, openclaw_scout
from .harness_scout import HarnessScout

_SCOUTS = {
    each.name: each for each in (claude_scout.SCOUT, codex_scout.SCOUT, openclaw_scout.SCOUT)
}
_OTHER = HarnessScout(  # a lemon that has none: starting one says it found no session to push into
    claude_scout.SCOUT.name,
    claude_scout.SCOUT.arm,
    claude_scout.SCOUT.reach,
    claude_scout.SCOUT.start,
    restartable=False,
)


def of(channel: str) -> tuple[HarnessScout, str]:
    """Its harness's scout, and its session as that scout names it."""
    name, colon, session = channel.partition(":")
    return (_SCOUTS[name], session) if colon and name in _SCOUTS else (_OTHER, channel)


def named(harness: str) -> HarnessScout:
    return _SCOUTS.get(harness, _OTHER)
