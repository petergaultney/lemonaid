"""Which harness's lemons lemonaid can switch to another model."""

from .claude import model_switch as claude
from .codex import model_switch as codex
from .models import Switcher


def of(channel: str) -> Switcher | None:
    match channel.partition(":")[0]:
        case "claude":
            return claude.SWITCHER
        case "codex":
            return codex.SWITCHER
        case _:
            return None
