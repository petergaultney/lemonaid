"""How each harness takes the docs lemonaid gives its lemons."""

import dataclasses
from collections import abc

from ..hooks import tool_calls


@dataclasses.dataclass(frozen=True)
class HarnessDocs:
    in_prompt: bool = False
    """Its launch can put docs in the system prompt, which its process keeps in every window."""
    limit: int | None = None
    """The most characters one delivery may hold, None for no limit."""
    given_classic: bool = False
    """lemonaid gives it the classic docs, which it doesn't load itself."""
    created: abc.Callable[[dict], abc.Iterable[str]] = lambda data: ()
    """The files a finished tool call created, where its hook runs for one."""


CLAUDE_LIMIT = 9_500  # leaves room under Claude's 10,000 for the wrapper text
_ALL = {
    "claude": HarnessDocs(in_prompt=True, limit=CLAUDE_LIMIT, created=tool_calls.created),
    "codex": HarnessDocs(given_classic=True),
}


def named(harness: str) -> HarnessDocs:
    return _ALL.get(harness, HarnessDocs())
