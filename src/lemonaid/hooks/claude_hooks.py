"""The hooks lemonaid installs in Claude Code, and whether Claude runs them."""

import json
import shlex
import typing as ty
from collections import abc
from pathlib import Path

from ..harness.claude import install_hooks
from ..log import get_logger
from .harness_hooks import HarnessHooks, docs_command

_log = get_logger("hooks.claude_hooks")

_MANAGED = Path("/Library/Application Support/ClaudeCode/managed-settings.json")


def _settings(path: Path) -> dict[str, ty.Any] | None:
    """*path*'s settings, {} when it doesn't exist, None when it can't be read."""
    try:
        found = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as exc:
        _log.warning("cannot read %s: %s", path, exc)
        return None

    return found if isinstance(found, dict) else None


def _project_settings(cwd: str) -> abc.Iterator[Path]:
    if not cwd:
        return

    for directory in (Path(cwd), *Path(cwd).parents):
        yield directory / ".claude" / "settings.json"
        yield directory / ".claude" / "settings.local.json"


_INBOX = (
    ("SessionStart", install_hooks.REGISTER_COMMAND, "register"),
    ("UserPromptSubmit", install_hooks.SUBMIT_COMMAND, "working"),
    ("Stop", install_hooks.NOTIFY_COMMAND, "needs-you"),
    ("PermissionRequest", install_hooks.NOTIFY_COMMAND, "needs-you"),
    ("Notification", install_hooks.NOTIFY_COMMAND, "needs-you"),
)


def docs_created_command() -> str:
    """Claude's PostToolUse docs hook, which starts lemonaid only for a Write that created
    a file."""
    script = "; ".join(
        [
            "d=$(cat)",
            'case "$d" in *\'"type":"create"\'*) ;; *) exit 0 ;; esac',
            f'printf "%s" "$d" | exec {docs_command("claude")}',
        ]
    )
    return f"sh -c {shlex.quote(script)}"


_LEGACY_OWN_EDIT_COMMAND = "sh -c " + shlex.quote(
    "; ".join(
        [
            "d=$(cat)",
            'v() { printf "%s" "$d" | tr ",{" "\\n\\n" | '
            'sed -n "s/^ *\\"$1\\" *: *\\"\\([^\\"]*\\)\\".*/\\1/p" | sort -u; }',
            "s=$(v session_id)",
            '[ -n "$s" ] && [ -d "${TMPDIR:-/tmp}/watch-doc/own/claude-$s" ] || exit 0',
            'case "$(v file_path)" in *.md*) ;; *) exit 0 ;; esac',
            'printf "%s" "$d" | exec lemonaid claude own-edit',
        ]
    )
)
# What `lemonaid claude hooks --own-edits` installed before 0.110: Edit and Write only.


def _without_legacy(path: Path, dry_run: bool) -> ty.Iterator[str]:
    for event in ("PreToolUse", "PostToolUse"):
        settings = install_hooks.load(path)
        if not install_hooks.has_command(
            settings.get("hooks", {}).get(event, []), _LEGACY_OWN_EDIT_COMMAND
        ):
            continue

        yield (
            f"would remove the Edit/Write-only own-edit {event} hook from {path}"
            if dry_run
            else install_hooks.uninstall(event, _LEGACY_OWN_EDIT_COMMAND, path)
        )


def _quits_reported(cwd: str) -> bool:
    """Once lemonaid's SessionEnd hook is in the user settings and no settings file Claude reads
    for the session sets `disableAllHooks`."""
    user = _settings(install_hooks.settings_path())
    if not user or not install_hooks.has_command(
        user.get("hooks", {}).get("SessionEnd", []), install_hooks.SESSION_END_COMMAND
    ):
        return False

    others = [_settings(path) for path in (_MANAGED, *_project_settings(cwd))]
    return all(
        settings is not None and settings.get("disableAllHooks") is not True
        for settings in (user, *others)
    )


def _settings_path() -> Path:
    return install_hooks.settings_path()


def _fields(event: str, name: str) -> dict[str, object]:
    # None clears `async` from a docs hook an earlier install made async: it delivers now.
    return {"async": None} if name == "docs" else {}


HOOKS = HarnessHooks(
    "claude",
    _settings_path,
    stop=install_hooks.WAITER_CHECK_COMMAND,
    session_end=install_hooks.SESSION_END_COMMAND,
    quits_reported=_quits_reported,
    inbox=_INBOX,
    own=(("PostToolUse", docs_created_command(), "docs"),),
    remove_older=_without_legacy,
    fields=_fields,
)
