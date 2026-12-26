"""The harnesses lemonaid installs hooks in."""

from . import claude_hooks, codex_hooks
from .harness_hooks import HarnessHooks

ALL = {each.name: each for each in (claude_hooks.HOOKS, codex_hooks.HOOKS)}


def named(harness: str) -> HarnessHooks | None:
    return ALL.get(harness)
