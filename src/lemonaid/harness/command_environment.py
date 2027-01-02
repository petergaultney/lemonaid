"""An environment without what belongs to the lemon whose command has it.

A tmux server hands the environment of the command that started it to every pane it ever
opens, Codex's shared daemon to every thread, and the scout host and the message delivery
service work for every lemon. A command some lemon runs can start any of them, and its
environment names that lemon's session and turns off color and pagers.

Each harness's `command_variables` module lists what it sets: `SESSION` names the session,
`SANDBOX` is set in its sandbox, and `OWN` are all that only it sets. `SHARED` are
variables that any agent may set, each with how this harness's value starts. `SETTINGS` are
other programs' variables, each with the value it gives. A variable a user sets to configure
the harness, such as `CODEX_HOME`, is in none of them. Those modules import nothing of
lemonaid's, so that any module can use this one, which the harnesses' `Program`s, reaching
most of lemonaid, don't allow.
"""

import types
from collections import abc

from .claude import command_variables as claude
from .codex import command_variables as codex

HARNESSES = (claude, codex)

_LEMONAIDS = frozenset(
    {
        "LEMONAID_ACTOR",
        "LEMONAID_CHANNEL",
        "LEMONAID_DOCS",
        "LEMONAID_DOCS_START",
        "LEMONAID_HANDOFF_TOKEN",
        "LEMONAID_LAUNCH_TOKEN",
        "LEMONAID_PROMPT",
        "LEMONAID_UNTRACKED",
        "OPENCLAW_SESSION_KEY",
    }
)  # lemonaid sets these for one lemon

_PANES = frozenset({"TMUX_PANE", "WEZTERM_PANE", "CMUX_SURFACE_ID"})


def _set_by(harness: types.ModuleType, env: abc.Mapping[str, str]) -> set[str]:
    """The names in *env* that only *harness* can have set; empty outside its commands."""
    return {
        name
        for name, value in env.items()
        if name in harness.OWN
        or (name in harness.SHARED and value.startswith(harness.SHARED[name]))
    }


def without(env: abc.Mapping[str, str]) -> dict[str, str]:
    """*env* without the variables that are some lemon's own, and without the settings of each
    harness that has set one of them.

    A setting goes only while it has the harness's value, so one the user made differently
    stays. The value the harness replaced is lost: only a shell's startup files restore it.
    """
    dropped = set(_LEMONAIDS)
    for harness in HARNESSES:
        if own := _set_by(harness, env):
            dropped |= own
            dropped |= {k for k, v in harness.SETTINGS.items() if env.get(k) == v}
    return {k: v for k, v in env.items() if k not in dropped}


def for_background(env: abc.Mapping[str, str]) -> dict[str, str]:
    """`without` for a process that has no terminal, so the pane it started from isn't its own."""
    return {k: v for k, v in without(env).items() if k not in _PANES}


def refusal(env: abc.Mapping[str, str], what: str) -> str:
    """Why a command with *env* must not start *what*, which would serve every lemon; "" when
    it may.

    On macOS a process stays in the sandbox it was started in, whatever its environment says.
    """
    if not any(env.get(each.SANDBOX) for each in HARNESSES):
        return ""

    return (
        f"{what} started from inside a harness's sandbox would keep every lemon it serves in "
        "that sandbox; run this command outside the sandbox"
    )
