"""The messages lemons ended their turns with, read back from their harnesses' transcripts.

Spawned threads and subagents are left out, as the Stop hook leaves them out. Each turn end carries
the commands run since the one before it, for patterns with an `after_command`.
"""

import datetime as dt
from collections import abc
from pathlib import Path

from ..log import get_logger
from . import claude_turns, codex_turns
from .harness_turns import HarnessTurns, Said, entries

_log = get_logger("rules.transcripts")
_ALL = (claude_turns.TURNS, codex_turns.TURNS)


def _recent(paths: abc.Iterable[Path], since: float) -> list[Path]:
    found = []
    for path in paths:
        try:
            if path.stat().st_mtime >= since:
                found.append(path)
        except OSError as error:
            _log.warning("cannot stat %s: %s", path, error)
    return found


def _since(saids: abc.Iterable[Said], since: dt.datetime) -> abc.Iterator[Said]:
    """The turns in one transcript that ended since *since*, the first also carrying the
    commands run before it."""
    earlier: list[str] = []
    for said in saids:
        if said.at < since:
            earlier.extend(said.ran)
            continue

        yield said._replace(ran=(*earlier, *said.ran))
        earlier = []


def commands_in(
    transcript: Path, read: abc.Callable[[dict], abc.Iterable[str]]
) -> abc.Iterator[str]:
    """Every command *read* finds in *transcript*'s entries."""
    for entry in entries(transcript):
        yield from read(entry)


def of(harness: str) -> HarnessTurns:
    """How to read *harness*'s turns. One lemonaid has no reader for is read as Codex's."""
    return next((each for each in _ALL if each.name == harness), codex_turns.TURNS)


def turn_ends(since: dt.datetime) -> abc.Iterator[Said]:
    """Every end-of-turn message since *since* in every harness's transcripts."""
    recent = [(each.read, _recent(each.transcripts(), since.timestamp())) for each in _ALL]
    for read, paths in recent:
        for path in paths:
            yield from _since(read(path), since)
