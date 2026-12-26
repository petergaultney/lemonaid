"""What a lemon's page asks its harness for."""

import dataclasses
import functools
from collections import abc
from pathlib import Path

from .. import slash
from ..conversation import entry
from ..inbox import db

LIMIT = 200  # messages a page shows, with the tool calls among them


def transcript(row: db.Notification) -> Path:
    return Path(str(row.metadata.get("transcript_path") or row.metadata.get("session_path") or ""))


def _changed(row: db.Notification) -> str:
    found = transcript(row).stat()
    return f"{found.st_mtime_ns}:{found.st_size}"


def _unread(row: db.Notification) -> list[entry.Entry]:
    raise OSError(f"lemonaid can't read a conversation on {row.channel}")


def _directory(row: db.Notification) -> str:
    return str(row.metadata.get("cwd") or Path.home())


def _as_read(row: db.Notification, entries: list[entry.Entry]) -> list[entry.Entry]:
    return entries


def _turn_started(row: db.Notification) -> object:
    return row.metadata.get("turn_started_at")


def _unlisted(harness: str, at: str) -> list[slash.entry.Command]:
    raise OSError(f"lemonaid can't list {harness}'s commands")


@dataclasses.dataclass(frozen=True)
class HarnessPage:
    name: str
    commands: abc.Callable[[str], list[slash.entry.Command]]
    """The commands its lemons take, given what `commands_kept_by` says. Raises OSError when the
    harness can't say."""
    commands_kept_by: abc.Callable[[db.Notification], str] = _directory
    """What lemons that take the same commands have in common."""
    conversation: abc.Callable[[db.Notification], list[entry.Entry]] = _unread
    """Raises OSError when the harness's record can't be read."""
    mark: abc.Callable[[db.Notification], str] = _changed
    """What changes whenever the lemon's conversation does, much cheaper to learn than the
    conversation. Raises OSError when it can't be learned."""
    current: abc.Callable[[db.Notification, list[entry.Entry]], list[entry.Entry]] = _as_read
    """A conversation read earlier, with what can change without its mark changing."""
    asked: abc.Callable[[db.Notification], object] = _turn_started
    """When the lemon's user last sent it a message, in epoch seconds, None where nothing
    recorded it."""


def unknown(harness: str) -> HarnessPage:
    return HarnessPage(harness, functools.partial(_unlisted, harness))
