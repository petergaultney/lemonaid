"""How a Claude session is resumed by command line."""

from collections import abc

from ..resume_line import ResumeLine

_CARRIED = frozenset({"--model", "--effort"})


def _carries(flag: str, value: str) -> str:
    return flag if flag in _CARRIED else ""


def _insert(
    head: abc.Sequence[str], added: abc.Sequence[str], rest: abc.Sequence[str]
) -> list[str]:
    """`lemonaid claude resume ID [PROMPT]` takes no flags, so it becomes the equivalent
    `lemonaid claude FLAGS --resume ID [PROMPT]`."""
    if rest[:1] == ["resume"] and len(rest) >= 2:
        return [*head, *added, "--resume", *rest[1:]]

    return [*head, *added, *rest]


RESUME = ResumeLine(
    "claude",
    "lemonaid claude resume {session_id}",
    outlives_directory=True,
    takes_prompt=True,
    carries=_carries,
    insert=_insert,
)
