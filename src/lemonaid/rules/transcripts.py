"""The messages lemons ended their turns with, read back from both harnesses' transcripts.

Claude writes one transcript entry per content block. A turn ended with an assistant
message's text when no tool call followed it before the next user entry, or before the
system entry Claude writes when a turn ends (a turn a background task starts has no
user entry before it). Codex records
each finished turn's final message as a `task_complete` event. Spawned threads and
subagents are left out in both, as the Stop hook leaves them out. Each turn end carries
the commands run since the one before it, for patterns with an `after_command`.
"""

import datetime as dt
import json
import os
import typing as ty
from collections import abc
from pathlib import Path

from ..harness.codex import daemon_setup
from ..log import get_logger
from . import commands

_log = get_logger("rules.transcripts")

_CLAUDE_TURN_ENDED = frozenset({"stop_hook_summary", "turn_duration"})


class Said(ty.NamedTuple):
    at: dt.datetime
    harness: str
    transcript: Path
    cwd: str
    text: str
    ran: tuple[str, ...]  # commands run since the transcript's previous turn end


def _entries(path: Path) -> abc.Iterator[dict]:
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


def _claude_text(entry: dict) -> abc.Iterator[str | None]:
    """Each text block's text, and None for each tool call, in an assistant entry."""
    for block in (entry.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and str(block.get("text", "")).strip():
            yield block["text"]
        elif block.get("type") == "tool_use":
            yield None


def _claude_turn_ends(
    entries: abc.Iterable[dict],
) -> abc.Iterator[tuple[dict, str, tuple[str, ...]]]:
    """(entry, text, commands run since the previous one) for each assistant message a
    Claude turn ended with."""
    said: tuple[dict, str] | None = None
    ran: list[str] = []
    for entry in entries:
        if entry.get("isSidechain") or entry.get("isApiErrorMessage"):
            continue

        ran.extend(commands.claude(entry))
        if entry.get("type") == "assistant":
            for text in _claude_text(entry):
                same = said and said[0].get("message", {}).get("id") == entry["message"].get("id")
                said = None if text is None else (entry, f"{said[1]}\n\n{text}" if same else text)
        elif said and (
            entry.get("type") == "user"
            or (entry.get("type") == "system" and entry.get("subtype") in _CLAUDE_TURN_ENDED)
        ):
            yield (said[0], said[1], tuple(ran))
            said, ran = None, []
    if said:
        yield (said[0], said[1], tuple(ran))


def _at(raw: object) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(raw)).astimezone()
    except ValueError:
        return None


def _claude(path: Path) -> abc.Iterator[Said]:
    for entry, text, ran in _claude_turn_ends(_entries(path)):
        if at := _at(entry.get("timestamp")):
            yield Said(at, "claude", path, str(entry.get("cwd") or ""), text, ran)


def _codex(path: Path) -> abc.Iterator[Said]:
    cwd = ""
    ran: list[str] = []
    for entry in _entries(path):
        payload = entry.get("payload") or {}
        ran.extend(commands.codex(entry))
        if entry.get("type") == "session_meta":
            if payload.get("parent_thread_id") or isinstance(payload.get("source"), dict):
                return  # a spawned thread

            cwd = str(payload.get("cwd") or "")
        elif entry.get("type") == "turn_context":
            cwd = str(payload.get("cwd") or cwd)
        elif (
            payload.get("type") == "task_complete"
            and isinstance(said := payload.get("last_agent_message"), str)
            and (at := _at(entry.get("timestamp")))
        ):
            yield Said(at, "codex", path, cwd, said, tuple(ran))
            ran = []


def _recent(paths: abc.Iterable[Path], since: float) -> list[Path]:
    found = []
    for path in paths:
        try:
            if path.stat().st_mtime >= since:
                found.append(path)
        except OSError as error:
            _log.warning("cannot stat %s: %s", path, error)
    return found


def _claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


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
    for entry in _entries(transcript):
        yield from read(entry)


def turn_ends(since: dt.datetime) -> abc.Iterator[Said]:
    """Every end-of-turn message since *since* in Claude's and Codex's transcripts."""
    cutoff = since.timestamp()
    claude = _recent((_claude_home() / "projects").glob("*/*.jsonl"), cutoff)
    codex_home = daemon_setup.codex_home()
    codex = _recent(
        (
            path
            for folder in ("sessions", "archived_sessions")
            for path in (codex_home / folder).rglob("rollout-*.jsonl")
        ),
        cutoff,
    )
    for read, paths in ((_claude, claude), (_codex, codex)):
        for path in paths:
            yield from _since(read(path), since)
