"""Install lemonaid's lemon-side hooks in Claude Code and Codex, without disturbing others.

Both read hooks in the same format, Claude from `~/.claude/settings.json` and Codex from
`~/.codex/hooks.json` (`$CODEX_HOME` moves it). Each gets the same five:

- PreToolUse and PostToolUse on every tool: own_change, so a lemon's own edits and pushes
  don't wake its waiters;
- Stop: block ending a turn while the attached brief's waiters aren't armed (stop_check);
  for a Claude lemon, it first starts the push scout when the session can take one;
- SessionStart: start a Claude lemon's push scout, or remind a lemon with an attached brief
  which waiters to arm;
- SessionEnd: record why the session ended, so a quit is told from a crash;
- docs, on SessionStart, PreToolUse and UserPromptSubmit, and in Claude on PostToolUse
  after a Write that created a file: deliver the docs the lemon's packages and triggers
  call for (`docs/hook.py`).

Claude also gets the hooks that put a session in the inbox: `lemonaid claude session-start`
registers it when it starts, `lemonaid claude submit` marks it working, and `lemonaid claude
notify` marks it as needing its user when it stops, asks a question or wants permission.

Codex also gets `lemonaid codex turn`, run without Codex waiting for it, on UserPromptSubmit,
PreToolUse, PostToolUse, Interrupt and PostModelRequest. It records the lemon's turns and what it is doing (`harness/codex/turns.py`), and clears a
permission notice when its requested tool starts or returns.

Each Codex handler gets a `statusMessage` naming it (`lemonaid: session-start`), and the
SessionStart and docs handlers `"additionalContextLimit": 0`, so the docs they inject
reach the model whole instead of as a head-and-tail preview.

Codex trusts a hook by a hash of it (`[hooks.state]` in its `config.toml`), so a hook this
adds or changes runs only once it is trusted again in Codex's `/hooks`.
"""

import os
import shlex
import typing as ty
from pathlib import Path

from ..harness.claude import install_hooks

HARNESSES = ("claude", "codex")


def _ungated_script(harness: str) -> str:
    return "; ".join(
        [
            "d=$(cat)",
            'v() { printf "%s" "$d" | tr ",{" "\\n\\n" | '
            'sed -n "s/^ *\\"$1\\" *: *\\"\\([^\\"]*\\)\\".*/\\1/p" | sort -u; }',
            "s=$(v session_id | head -n1)",
            '[ -n "$s" ] || exit 0',
            f'printf "%s" "$d" | exec lemonaid hooks own-change --harness {harness}',
        ]
    )


def _own_change_script(harness: str) -> str:
    return _ungated_script(harness).replace(
        '[ -n "$s" ] || exit 0',
        "; ".join(
            [
                f'w="${{LEMONAID_STATE_DIR:-$HOME/.local/state/lemonaid}}/own-edits/{harness}-$s"',
                '[ -n "$s" ] && [ -d "$w" ] || exit 0',
                'set -- "$w"/*.doc',
                '[ -e "$w/brief" ] || [ -e "$1" ] || case "$d" in *git*push*) ;; *) exit 0 ;; esac',
            ]
        ),
    )


def own_change_command(harness: str) -> str:
    """Skip unbriefed sessions without doc watches or pushes in the shell."""
    return f"sh -c {shlex.quote(_own_change_script(harness))}"


def previous_own_change_command(harness: str) -> str:
    """The pre-unified command gated on a running waiter's registrations."""
    script = _ungated_script(harness).replace(
        '[ -n "$s" ] || exit 0',
        "; ".join(
            [
                f'w="${{LEMONAID_STATE_DIR:-$HOME/.local/state/lemonaid}}/own-edits/{harness}-$s"',
                '[ -n "$s" ] && [ -d "$w" ] || exit 0',
                'set -- "$w"/*.doc',
                '[ -e "$1" ] || case "$d" in *git*push*) ;; *) exit 0 ;; esac',
            ]
        ),
    )
    return f"sh -c {shlex.quote(script)}"


_CLAUDE_INBOX = (
    ("SessionStart", install_hooks.REGISTER_COMMAND, "register"),
    ("UserPromptSubmit", install_hooks.SUBMIT_COMMAND, "working"),
    ("Stop", install_hooks.NOTIFY_COMMAND, "needs-you"),
    ("PermissionRequest", install_hooks.NOTIFY_COMMAND, "needs-you"),
    ("Notification", install_hooks.NOTIFY_COMMAND, "needs-you"),
)
_MATCHERS = {"PermissionRequest": "AskUserQuestion", "Notification": "permission_prompt"}
_PURPOSES = {
    "register": "add each session to the inbox when it starts",
    "working": "show a session as working when you send it a prompt",
    "needs-you": "mark a session as needing you",
    "own-change": "keep a lemon's own edits and pushes from waking it",
    "stop": "check that a lemon with a brief is being watched before its turn ends",
    "session-start": "start watching for a lemon with a brief",
    "session-end": "tell a session you quit from one that crashed",
    "docs": "give a lemon the docs its work calls for",
    "turn": "record a lemon's turns and what it is doing",
}

_CODEX_TURN_COMMAND = "lemonaid codex turn"
_CODEX_TOOL_USED_COMMAND = "lemonaid codex tool-used"  # before the turn hook took its place
SESSION_END_CODEX = "lemonaid codex session-end"


def stop_command(harness: str) -> str:
    return (
        install_hooks.WAITER_CHECK_COMMAND
        if harness == "claude"
        else f"lemonaid hooks stop --harness {harness}"
    )


def session_start_command(harness: str) -> str:
    return f"lemonaid hooks session-start --harness {harness}"


def session_end_command(harness: str) -> str:
    return install_hooks.SESSION_END_COMMAND if harness == "claude" else SESSION_END_CODEX


def docs_command(harness: str) -> str:
    return f"lemonaid hooks docs --harness {harness}"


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


def status_message(name: str) -> str:
    """How Codex titles lemonaid's handler *name* in `/hooks`."""
    return f"lemonaid: {name}"


def _handler_fields(harness: str, event: str, name: str) -> dict[str, object]:
    """Codex titles a hook in `/hooks`, and while it runs, by its `statusMessage`."""
    # None clears `async` from a docs hook an earlier install made async: it delivers now.
    waits = {"async": True if name == "turn" else None} if name in ("turn", "docs") else {}
    if harness != "codex":
        return waits

    return {
        "statusMessage": status_message(name),
        **({"additionalContextLimit": 0} if event == "SessionStart" or name == "docs" else {}),
        **({"timeout": 3} if event == "SessionEnd" else {}),  # Codex's longest; 1s by default
        **waits,
    }


def hooks(harness: str) -> list[tuple[str, str, str]]:
    """(event, command, name) for every hook lemonaid installs in `harness`."""
    return [
        *(_CLAUDE_INBOX if harness == "claude" else ()),
        ("PreToolUse", own_change_command(harness), "own-change"),
        ("PostToolUse", own_change_command(harness), "own-change"),
        ("Stop", stop_command(harness), "stop"),
        ("SessionStart", session_start_command(harness), "session-start"),
        ("SessionEnd", session_end_command(harness), "session-end"),
        *(
            (event, docs_command(harness), "docs")
            for event in ("SessionStart", "PreToolUse", "UserPromptSubmit")
        ),
        *([("PostToolUse", docs_created_command(), "docs")] if harness == "claude" else []),
        *(
            [
                (event, _CODEX_TURN_COMMAND, "turn")
                for event in (
                    "UserPromptSubmit",
                    "PreToolUse",
                    "PostToolUse",
                    "Interrupt",
                    "PostModelRequest",
                )
            ]
            if harness == "codex"
            else []
        ),
    ]


def settings_path(harness: str) -> Path:
    if harness == "claude":
        return install_hooks.settings_path()

    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "hooks.json"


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


def install(
    harness: str,
    path: Path | None = None,
    dry_run: bool = False,
    events: ty.Collection[str] = (),
) -> list[str]:
    """Add lemonaid's hooks (only those for `events`, when given); the lines to print."""
    path = path or settings_path(harness)
    migrated = []
    for previous, event in (
        (command, event)
        for command in (
            previous_own_change_command(harness),
            f"sh -c {shlex.quote(_ungated_script(harness))}",
            *([_CODEX_TOOL_USED_COMMAND] if harness == "codex" else []),
        )
        for event in ("PreToolUse", "PostToolUse")
    ):
        if (not events or event in events) and install_hooks.has_command(
            install_hooks.load(path).get("hooks", {}).get(event, []), previous
        ):
            migrated.append(
                f"would replace the previous own-change {event} hook in {path}"
                if dry_run
                else install_hooks.uninstall(event, previous, path)
            )
    return [
        *migrated,
        *(_without_legacy(path, dry_run) if harness == "claude" else []),
        *(
            install_hooks.install(
                event,
                command,
                path,
                dry_run,
                matcher=_MATCHERS.get(event, ""),
                fields=_handler_fields(harness, event, name),
                purpose=_PURPOSES[name],
                keep_scope=(event, command, name) not in _CLAUDE_INBOX,
            )
            for event, command, name in hooks(harness)
            if not events or event in events
        ),
    ]


def uninstall(harness: str, path: Path | None = None, events: ty.Collection[str] = ()) -> list[str]:
    path = path or settings_path(harness)
    return [
        install_hooks.uninstall(event, command, path)
        for event, command, _ in hooks(harness)
        if not events or event in events
    ]
