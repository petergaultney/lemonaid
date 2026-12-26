"""What reading back the turns of a harness's lemons takes of it."""

import dataclasses
import datetime as dt
import json
import typing as ty
from collections import abc
from pathlib import Path

from ..log import get_logger

_log = get_logger("rules.harness_turns")


class Said(ty.NamedTuple):
    at: dt.datetime
    harness: str
    transcript: Path
    cwd: str
    text: str
    ran: tuple[str, ...]  # commands run since the transcript's previous turn end


def entries(path: Path) -> abc.Iterator[dict]:
    try:
        with path.open() as lines:
            for line in lines:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(entry, dict):
                    yield entry
    except OSError as error:
        _log.warning("cannot read %s: %s", path, error)


def at(raw: object) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(raw)).astimezone()
    except ValueError:
        return None


def last_message(data: dict) -> str:
    said = data.get("last_assistant_message")
    return said if isinstance(said, str) else ""


@dataclasses.dataclass(frozen=True)
class HarnessTurns:
    name: str
    transcripts: abc.Callable[[], abc.Iterable[Path]]
    read: abc.Callable[[Path], abc.Iterator[Said]]
    """The turns in one transcript, oldest first."""
    commands: abc.Callable[[dict], abc.Iterable[str]]
    """The commands in one entry of a transcript."""
    final_message: abc.Callable[[dict], str] = last_message
    """The message a turn ended with, given the Stop hook's data."""
    unattended: abc.Callable[[], bool] = lambda: False
    """Whether the session this process belongs to only prints an answer and exits."""
