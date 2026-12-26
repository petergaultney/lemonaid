"""The turns in Codex's rollouts, which record each finished one's final message as a
`task_complete` event."""

from collections import abc
from pathlib import Path

from ..harness.codex import daemon_setup
from . import commands
from .harness_turns import HarnessTurns, Said, at, entries


def _read(path: Path) -> abc.Iterator[Said]:
    cwd = ""
    ran: list[str] = []
    for entry in entries(path):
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
            and (ended := at(entry.get("timestamp")))
        ):
            yield Said(ended, "codex", path, cwd, said, tuple(ran))
            ran = []


def _transcripts() -> abc.Iterator[Path]:
    home = daemon_setup.codex_home()
    return (
        path
        for folder in ("sessions", "archived_sessions")
        for path in (home / folder).rglob("rollout-*.jsonl")
    )


TURNS = HarnessTurns("codex", _transcripts, _read, commands.codex)
