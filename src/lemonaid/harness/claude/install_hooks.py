"""Add lemonaid's hooks to Claude Code's settings, without disturbing yours.

Edits are additive and idempotent: an existing hook with the same command is
left alone, and hooks lemonaid did not write are never touched.
"""

import json
import re
import shlex
import typing as ty
from pathlib import Path

REGISTER_COMMAND = "lemonaid claude session-start"
# Registers every session at birth, so one nobody has talked to yet can be restored.
SUBMIT_COMMAND = "lemonaid claude submit"
NOTIFY_COMMAND = "lemonaid claude notify"
WAITER_CHECK_COMMAND = "lemonaid claude waiter-check"
SESSION_END_COMMAND = "lemonaid claude session-end"
_STATUS_NOTE_SCRIPT = "; ".join(
    [
        "d=$(cat)",
        'v() { printf "%s" "$d" | tr ",{" "\\n\\n" | '
        'sed -n "s/^ *\\"$1\\" *: *\\"\\([^\\"]*\\)\\".*/\\1/p" | sort -u; }',
        "s=$(v session_id)",
        "p=$(v prompt_id)",
        'f="${LEMONAID_STATE_DIR:-$HOME/.local/state/lemonaid}/status-note/$s"',
        '[ -n "$s" ] && [ -n "$p" ] && [ "$(cat "$f" 2>/dev/null)" = "$p" ] && exit 0',
        'printf "%s" "$d" | exec lemonaid claude status-note',
    ]
)
# Every tool call runs this, so a call later in a turn than the first exits in the
# shell, without starting Python. `v` lists each distinct value of a key at any
# depth (a key inside a string value has escaped quotes and is not matched), so a
# tool_response object carrying its own prompt_id gives two values, matches no
# seen file, and goes on to Python, which reads the top-level ones.
STATUS_NOTE_COMMAND = f"sh -c {shlex.quote(_STATUS_NOTE_SCRIPT)}"


def settings_path() -> Path:
    return Path.home() / ".claude" / "settings.json"


def load(path: Path) -> dict:
    if not path.exists():
        return {}

    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON ({e}); fix it before installing hooks") from e


def _runs(hook: object, command: str) -> bool:
    return isinstance(hook, dict) and hook.get("command") == command


def has_command(entries: ty.Iterable[dict], command: str) -> bool:
    return any(_runs(hook, command) for entry in entries for hook in entry.get("hooks", []))


_IGNORE_MATCHERS = ("UserPromptSubmit", "Stop")
# The harnesses run these events' hooks whatever their entry's matcher says.


def _matches(pattern: str, value: str) -> bool:
    """Whether a hook entry's matcher covers `value`, or every value when that is empty.

    Claude reads a matcher of plain words and `|` as exact names, and any other as a regex.
    """
    if pattern in ("", "*"):
        return True

    if not value:
        return False

    if re.fullmatch(r"[\w|]+", pattern):
        return value in pattern.split("|")

    try:
        return re.search(pattern, value) is not None
    except re.error:
        return False


def covers(entries: ty.Iterable[dict], event: str, command: str, matcher: str = "") -> bool:
    """Whether `command` runs on `event` for what `matcher` names, not only for something else."""
    return any(
        has_command([entry], command)
        and (event in _IGNORE_MATCHERS or _matches(entry.get("matcher") or "", matcher))
        for entry in entries
    )


def _present(
    entries: ty.Iterable[dict], event: str, command: str, matcher: str, keep_scope: bool
) -> bool:
    return has_command(entries, command) if keep_scope else covers(entries, event, command, matcher)


def _with_hook(
    settings: dict,
    event: str,
    command: str,
    matcher: str = "",
    fields: ty.Mapping[str, object] = {},
    keep_scope: bool = True,
) -> tuple[dict, bool]:
    """`settings` plus a hook for `command` carrying `fields`, and whether anything changed.
    A field set to None is removed from the hook. `keep_scope` is as in `install`."""
    hooks = settings.setdefault("hooks", {})
    entries = hooks.setdefault(event, [])

    existing = [
        hook for entry in entries for hook in entry.get("hooks", []) if _runs(hook, command)
    ]
    stale = [hook for hook in existing if any(hook.get(k) != v for k, v in fields.items())]
    for hook in stale:
        hook.update({k: v for k, v in fields.items() if v is not None})
        for key in [k for k, v in fields.items() if v is None]:
            hook.pop(key, None)
    if _present(entries, event, command, matcher, keep_scope):
        return settings, bool(stale)

    entries.append(
        {
            **({"matcher": matcher} if matcher else {}),
            "hooks": [
                {
                    "type": "command",
                    "command": command,
                    **{k: v for k, v in fields.items() if v is not None},
                }
            ],
        }
    )
    return settings, True


def _write(path: Path, settings: dict) -> None:
    """Replace the settings file whole: a partial write is a file Claude Code will not start with.

    The file is commonly a symlink into a dotfiles repo. Replacing the link itself would
    leave a plain file in its place and the dotfile behind, so the write goes to the target.
    """
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.lemonaid-tmp")
    tmp.write_text(json.dumps(settings, indent=2) + "\n")
    tmp.replace(target)


def install(
    event: str,
    command: str,
    path: Path | None = None,
    dry_run: bool = False,
    matcher: str = "",
    fields: ty.Mapping[str, object] = {},
    purpose: str = "",
    keep_scope: bool = True,
) -> str:
    """Add a hook running `command` on `event` (for tools `matcher` names), or set `fields` on it.

    With `keep_scope`, a hook the user limited with another matcher counts as installed.
    Without it, one that misses what `matcher` names gets an entry beside it.
    Returns the line to print, which says the hook's `purpose` in place of its command.
    """
    path = path or settings_path()
    settings = load(path)
    present = _present(
        settings.get("hooks", {}).get(event, []), event, command, matcher, keep_scope
    )
    settings, changed = _with_hook(settings, event, command, matcher, fields, keep_scope)

    if not changed:
        return f"{event} hook already installed in {path}"

    if dry_run:
        return f"would {'update' if present else 'add'} {event} -> {purpose or command} in {path}"

    _write(path, settings)
    return f"{'updated' if present else 'installed'} {event} -> {purpose or command} in {path}"


def uninstall(event: str, command: str, path: Path | None = None) -> str:
    """Remove the `event` hook lemonaid installed for `command`, and nothing else."""
    path = path or settings_path()
    settings = load(path)
    entries = settings.get("hooks", {}).get(event, [])

    if not has_command(entries, command):
        return f"no lemonaid {event} hook in {path}"

    kept = [
        {**entry, "hooks": others} if has_command([entry], command) else entry
        for entry in entries
        if (others := [h for h in entry.get("hooks", []) if not _runs(h, command)])
        or not has_command([entry], command)
    ]

    if kept:
        settings["hooks"][event] = kept
    else:
        del settings["hooks"][event]

    _write(path, settings)
    return f"removed {event} hook from {path}"


def install_session_start(path: Path | None = None, dry_run: bool = False) -> str:
    return install("SessionStart", REGISTER_COMMAND, path, dry_run, keep_scope=False)


def uninstall_session_start(path: Path | None = None) -> str:
    return uninstall("SessionStart", REGISTER_COMMAND, path)
