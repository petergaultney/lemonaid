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

import shlex
import typing as ty
from pathlib import Path

from ..harness.claude import install_hooks
from . import harness_hooks, harnesses

HARNESSES = tuple(harnesses.ALL)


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


def session_start_command(harness: str) -> str:
    return f"lemonaid hooks session-start --harness {harness}"


def hooks(harness: harness_hooks.HarnessHooks) -> list[harness_hooks.Hook]:
    """Every hook lemonaid installs in *harness*."""
    name = harness.name
    return [
        *harness.inbox,
        ("PreToolUse", own_change_command(name), "own-change"),
        ("PostToolUse", own_change_command(name), "own-change"),
        ("Stop", harness.stop, "stop"),
        ("SessionStart", session_start_command(name), "session-start"),
        ("SessionEnd", harness.session_end, "session-end"),
        *(
            (event, harness_hooks.docs_command(name), "docs")
            for event in ("SessionStart", "PreToolUse", "UserPromptSubmit")
        ),
        *harness.own,
    ]


def install(
    harness: str,
    path: Path | None = None,
    dry_run: bool = False,
    events: ty.Collection[str] = (),
) -> list[str]:
    """Add lemonaid's hooks (only those for `events`, when given); the lines to print."""
    target = harnesses.ALL[harness]
    path = path or target.settings_path()
    migrated = []
    for previous, event in (
        (command, event)
        for command in (
            previous_own_change_command(harness),
            f"sh -c {shlex.quote(_ungated_script(harness))}",
            *target.replaced,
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
        *target.remove_older(path, dry_run),
        *(
            install_hooks.install(
                event,
                command,
                path,
                dry_run,
                matcher=_MATCHERS.get(event, ""),
                fields=target.fields(event, name),
                purpose=_PURPOSES[name],
                keep_scope=(event, command, name) not in target.inbox,
            )
            for event, command, name in hooks(target)
            if not events or event in events
        ),
    ]


def uninstall(harness: str, path: Path | None = None, events: ty.Collection[str] = ()) -> list[str]:
    target = harnesses.ALL[harness]
    path = path or target.settings_path()
    return [
        install_hooks.uninstall(event, command, path)
        for event, command, _ in hooks(target)
        if not events or event in events
    ]
