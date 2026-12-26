"""Code outside a harness's own modules asks an interface the harness supplies, rather than
comparing against the harness's name."""

import ast
from collections import abc
from pathlib import Path

import lemonaid

_ROOT = Path(lemonaid.__file__).parent
_HARNESSES = ("claude", "codex", "openclaw", "opencode")
_NAMES = {*_HARNESSES, *(f"{each}:" for each in _HARNESSES)}

# How many comparisons each module still has. Lower a count, or remove its line, as they go;
# never add one: supply what the module needs through a harness's interface instead.
_ALLOWED = {
    "brief/handoff/coordinator.py": 1,
    "brief/handoff/gone.py": 1,
    "brief/handoff/launch.py": 2,
    "brief/handoff/request.py": 1,
    "brief/handoff/shell.py": 1,
    "brief/lemon.py": 2,
    "docs/launch.py": 1,
    "front_end/tmux/adapter.py": 1,
    "front_end/tmux/session.py": 2,
    "handlers.py": 1,
    "hooks/cli.py": 1,
    "hooks/own_change.py": 1,
    "hooks/session_brief.py": 1,
    "inbox/scout_revival.py": 1,
    "inbox/tui/edits/handoff_dialog.py": 1,
    "launch/command.py": 2,
    "launch/hosted.py": 1,
    "launch/move/planning.py": 2,
    "launch/restart/planning.py": 2,
    "lemon_facts/listing.py": 1,
    "lemon_watchers/watcher.py": 2,
    "messages/autoresume_tmux.py": 1,
    "messages/service.py": 1,
    "messages/to_brief.py": 1,
    "places/archive_scope.py": 1,
    "restore/carried.py": 2,
    "restore/launch.py": 1,
    "restore/prompt.py": 1,
    "resume.py": 2,
    "watch/push_scout.py": 1,
    "watch/reconcile.py": 1,
}


def _is_harness_module(path: Path) -> bool:
    parts = path.relative_to(_ROOT).parts
    return parts[0] == "harness" or path.name.startswith(_HARNESSES) or "migrations" in parts


def _names_one(node: ast.AST) -> bool:
    return any(
        (isinstance(each, ast.Constant) and each.value in _NAMES)
        or (isinstance(each, ast.Attribute) and ast.unparse(each) == "sessions.PREFIX")
        for each in ast.walk(node)
    )


def _comparisons(source: str) -> abc.Iterator[int]:
    """The lines that choose what to do by a harness's name."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare):
            chooses = any(_names_one(each) for each in (node.left, *node.comparators))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            chooses = node.func.attr == "startswith" and any(map(_names_one, node.args))
        else:
            chooses = isinstance(node, ast.match_case) and _names_one(node.pattern)
        if chooses:
            yield node.pattern.lineno if isinstance(node, ast.match_case) else node.lineno


def test_no_new_comparison_against_a_harness_name():
    found = {
        str(path.relative_to(_ROOT)): lines
        for path in sorted(_ROOT.rglob("*.py"))
        if not _is_harness_module(path) and (lines := sorted(_comparisons(path.read_text())))
    }

    changed = {
        name: f"lines {found.get(name, [])}, expected {_ALLOWED.get(name, 0)}"
        for name in {*found, *_ALLOWED}
        if len(found.get(name, [])) != _ALLOWED.get(name, 0)
    }
    assert changed == {}
