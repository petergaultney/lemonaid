"""What a session's start does for its own harness, around claiming the brief waiting for it."""

import dataclasses
from collections import abc

from . import claude_start, codex_start


@dataclasses.dataclass(frozen=True)
class HarnessStart:
    before: abc.Callable[[dict], str] = lambda data: ""
    """Runs before the brief is claimed, given the hook's data. Returns the channel whose brief
    and inbox name it moved to this session, if any."""
    after: abc.Callable[[str], None] = lambda session: None
    """Runs once the brief and the name waiting with it are claimed."""


_ALL = {
    "claude": HarnessStart(before=claude_start.carry_across_clear),
    "codex": HarnessStart(before=codex_start.register, after=codex_start.push_name),
}


def named(harness: str) -> HarnessStart:
    return _ALL.get(harness, HarnessStart())
