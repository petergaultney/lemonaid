"""What installing lemonaid's hooks in a harness, and trusting them, takes of it."""

import dataclasses
import typing as ty
from collections import abc
from pathlib import Path

Hook = tuple[str, str, str]  # event, command, name


def docs_command(harness: str) -> str:
    return f"lemonaid hooks docs --harness {harness}"


def _no_fields(event: str, name: str) -> dict[str, object]:
    return {}


def _nothing_older(path: Path, dry_run: bool) -> ty.Iterator[str]:
    yield from ()


@dataclasses.dataclass(frozen=True)
class HarnessHooks:
    name: str
    settings_path: abc.Callable[[], Path]
    stop: str
    """The command of its Stop hook."""
    session_end: str
    """The command of its SessionEnd hook."""
    quits_reported: abc.Callable[[str], bool]
    """Whether the harness, run in a directory, tells lemonaid when someone quits it."""
    inbox: tuple[Hook, ...] = ()
    """The hooks that put a session in the inbox, installed ahead of the ones every harness gets."""
    own: tuple[Hook, ...] = ()
    """Its other hooks, installed after the ones every harness gets."""
    replaced: tuple[str, ...] = ()
    """Tool hooks an earlier install added, which the current ones replace."""
    remove_older: abc.Callable[[Path, bool], ty.Iterator[str]] = _nothing_older
    """Take out hooks an earlier install added in another way: (settings, dry run) to lines."""
    fields: abc.Callable[[str, str], dict[str, object]] = _no_fields
    """The fields a handler for (event, name) takes beside its command."""
