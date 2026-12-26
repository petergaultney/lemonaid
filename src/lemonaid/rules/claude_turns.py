"""The turns in Claude Code's transcripts.

Claude writes one transcript entry per content block. A turn ended with an assistant
message's text when no tool call followed it before the next user entry, or before the
system entry Claude writes when a turn ends (a turn a background task starts has no
user entry before it).
"""

import os
from collections import abc
from pathlib import Path

from ..harness.claude import notify, print_mode
from . import commands
from .harness_turns import HarnessTurns, Said, at, entries

_TURN_ENDED = frozenset({"stop_hook_summary", "turn_duration"})


def _text(entry: dict) -> abc.Iterator[str | None]:
    """Each text block's text, and None for each tool call, in an assistant entry."""
    for block in (entry.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and str(block.get("text", "")).strip():
            yield block["text"]
        elif block.get("type") == "tool_use":
            yield None


def _turn_ends(
    found: abc.Iterable[dict],
) -> abc.Iterator[tuple[dict, str, tuple[str, ...]]]:
    """(entry, text, commands run since the previous one) for each assistant message a
    Claude turn ended with."""
    said: tuple[dict, str] | None = None
    ran: list[str] = []
    for entry in found:
        if entry.get("isSidechain") or entry.get("isApiErrorMessage"):
            continue

        ran.extend(commands.claude(entry))
        if entry.get("type") == "assistant":
            for text in _text(entry):
                same = said and said[0].get("message", {}).get("id") == entry["message"].get("id")
                said = None if text is None else (entry, f"{said[1]}\n\n{text}" if same else text)
        elif said and (
            entry.get("type") == "user"
            or (entry.get("type") == "system" and entry.get("subtype") in _TURN_ENDED)
        ):
            yield (said[0], said[1], tuple(ran))
            said, ran = None, []
    if said:
        yield (said[0], said[1], tuple(ran))


def _read(path: Path) -> abc.Iterator[Said]:
    for entry, text, ran in _turn_ends(entries(path)):
        if ended := at(entry.get("timestamp")):
            yield Said(ended, "claude", path, str(entry.get("cwd") or ""), text, ran)


def _home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _transcripts() -> abc.Iterator[Path]:
    return (_home() / "projects").glob("*/*.jsonl")


def _final_message(data: dict) -> str:
    return notify.final_message(data)


def _unattended() -> bool:
    return print_mode.is_print_session()


TURNS = HarnessTurns("claude", _transcripts, _read, commands.claude, _final_message, _unattended)
