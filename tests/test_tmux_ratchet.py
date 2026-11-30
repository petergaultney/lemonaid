"""Ratchet: code outside `lemonaid/front_end/tmux/` reaches tmux only from files listed in
_ALLOWED, other than through tmux's front end (`front_end/tmux/adapter.py`).

Delete names from _ALLOWED as files stop importing `lemonaid.front_end.tmux` or spawning `tmux`;
a file may not be added.

The check sees imports of `tmux` and list literals that start with "tmux"; a tuple, a
shell string or `shutil.which("tmux")` is not detected, so a pass is not proof that
nothing outside `front_end/tmux/` spawns it.
"""

import ast
from pathlib import Path

_SRC = Path(__file__).parent.parent / "src" / "lemonaid"

_ALLOWED: set[str] = {
    "brief/children_cli.py",
    "brief/dismiss.py",
    "brief/handoff/pane.py",
    "brief/popup.py",
    "brief/session.py",
    "brief/sidebar.py",
    "cli.py",
    "daily_date.py",
    "go.py",
    "handlers.py",
    "harness/claude/status_note.py",
    "inbox/doctor.py",
    "inbox/resume_archived.py",
    "inbox/self_session.py",
    "inbox/tui/app.py",
    "inbox/tui/watchers/focus.py",
    "inbox/unarchive.py",
    "launch/command.py",
    "launch/window.py",
    "lemon_watchers/common.py",
    "lemon_watchers/watcher.py",
    "messages/autoresume_tmux.py",
    "places/escape.py",
    "places/inbox_cleanup.py",
    "places/lifecycle.py",
    "places/ownership.py",
    "places/plan.py",
    "places/session.py",
    "places/target.py",
    "places/teardown.py",
    "places/windows.py",
    "places/workspace.py",
    "skills/install.py",
    "watch/briefs_orphans.py",
}


_TMUX = "lemonaid.front_end.tmux"
_ADAPTER = f"{_TMUX}.adapter"  # tmux's front end, which code outside tmux may use


def _reaches_tmux(module: str) -> bool:
    return (module == _TMUX or module.startswith(f"{_TMUX}.")) and not module.startswith(_ADAPTER)


def _absolute(node: ast.ImportFrom, package: str) -> str:
    if not node.level:
        return node.module or ""

    base = package.split(".")[: len(package.split(".")) - node.level + 1]
    return ".".join([*base, *([node.module] if node.module else [])])


def _couples_to_tmux(tree: ast.AST, package: str) -> bool:
    """*package* is the file's own dotted package, against which relative imports resolve."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = _absolute(node, package)
            if any(
                _reaches_tmux(f"{module}.{alias.name}")
                if module in (_TMUX, "lemonaid.front_end")
                else _reaches_tmux(module)
                for alias in node.names
            ):
                return True

        if isinstance(node, ast.Import) and any(_reaches_tmux(a.name) for a in node.names):
            return True

        if (
            isinstance(node, ast.List)
            and node.elts
            and isinstance(node.elts[0], ast.Constant)
            and node.elts[0].value == "tmux"
        ):
            return True

    return False


def _coupled_files() -> set[str]:
    return {
        rel.as_posix()
        for path in _SRC.rglob("*.py")
        if (rel := path.relative_to(_SRC)).parts[:2] != ("front_end", "tmux")
        and _couples_to_tmux(ast.parse(path.read_text()), ".".join(["lemonaid", *rel.parts[:-1]]))
    }


def test_no_new_files_couple_to_tmux() -> None:
    assert _coupled_files() - _ALLOWED == set()


def test_allowlist_has_no_stale_entries() -> None:
    assert _ALLOWED - _coupled_files() == set()
