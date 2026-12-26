"""The hooks lemonaid installs in Codex, and whether Codex runs them.

Codex trusts a hook by a hash of it, so changing one of these stops it until it is trusted
again in Codex's `/hooks`.
"""

import os
from pathlib import Path

from ..harness.codex import daemon_setup, hook_trust
from .harness_hooks import HarnessHooks

_TURN_COMMAND = "lemonaid codex turn"
_TOOL_USED_COMMAND = "lemonaid codex tool-used"  # before the turn hook took its place


def status_message(name: str) -> str:
    """How Codex titles lemonaid's handler *name* in `/hooks`."""
    return f"lemonaid: {name}"


def _fields(event: str, name: str) -> dict[str, object]:
    """Codex titles a hook in `/hooks`, and while it runs, by its `statusMessage`."""
    # None clears `async` from a docs hook an earlier install made async: it delivers now.
    waits = {"async": True if name == "turn" else None} if name in ("turn", "docs") else {}
    return {
        "statusMessage": status_message(name),
        **({"additionalContextLimit": 0} if event == "SessionStart" or name == "docs" else {}),
        **({"timeout": 3} if event == "SessionEnd" else {}),  # Codex's longest; 1s by default
        **waits,
    }


def _settings_path() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "hooks.json"


def _quits_reported(cwd: str) -> bool:
    """Only once the SessionEnd hook is trusted at its current hash and enabled, which Codex
    itself answers, and with its shared app-server daemon off: a session in the daemon reports
    nothing when quit."""
    home = daemon_setup.codex_home()
    return hook_trust.session_end_runs(
        home, _settings_path(), status_message("session-end")
    ) and not daemon_setup.daemon_auto_start_warning(home)


HOOKS = HarnessHooks(
    "codex",
    _settings_path,
    stop="lemonaid hooks stop --harness codex",
    session_end="lemonaid codex session-end",
    quits_reported=_quits_reported,
    own=tuple(
        (event, _TURN_COMMAND, "turn")
        for event in (
            "UserPromptSubmit",
            "PreToolUse",
            "PostToolUse",
            "Interrupt",
            "PostModelRequest",
        )
    ),
    replaced=(_TOOL_USED_COMMAND,),
    fields=_fields,
)
