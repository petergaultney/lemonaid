"""Codex's commands: a few of its built-ins, which nothing reports, and the skills its app server
lists, which its prompt takes as `$name`."""

from collections import abc
from pathlib import Path

from ..harness.codex import app_server
from .entry import Command

_TERMINAL = "shows only in the terminal"

# Codex's TUI keeps its slash commands in code (`codex-rs/tui/src/slash_command.rs`), and its app
# server doesn't list them. These are the ones that do something from a lemon's page, with their
# words from codex-cli 0.172. Left out: those that open a picker (/model, /permissions, /resume,
# /mention) and those that only arrange the terminal (/theme, /statusline, /title).
BUILT_IN = (
    Command("/compact", "", "summarize conversation to prevent hitting the context limit"),
    Command("/new", "", "start a new chat during a conversation"),
    Command("/clear", "", "clear the terminal and start a new chat"),
    Command("/init", "", "create an AGENTS.md file with instructions for Codex"),
    Command(
        "/review", "", "review my current changes and find issues", "opens a picker in the terminal"
    ),
    Command("/rename", "[name]", "rename the current thread"),
    Command("/goal", "[goal]", "set or view the goal for a long-running task"),
    Command("/status", "", "show current session configuration and token usage", _TERMINAL),
    Command("/diff", "", "show git diff (including untracked files)", _TERMINAL),
)


def skills(answer: abc.Mapping) -> list[Command]:
    """The enabled skills in a `skills/list` *answer*."""
    return [
        Command(f"${skill['name']}", "", str(skill.get("description") or ""))
        for each in answer.get("data", [])
        for skill in each.get("skills", [])
        if skill.get("enabled", True)
    ]


def read(cwd: Path, timeout: float) -> list[Command]:
    """What a Codex session in *cwd* takes: its built-ins, even when the app server can't say
    which skills it has."""

    def ask(server: app_server.Server) -> list[Command]:
        [reply] = server.ask([("skills/list", {"cwds": [str(cwd)]})], timeout)
        return skills(reply.get("result") or {})

    return [*BUILT_IN, *app_server.once(ask, "skills", [], timeout)]
