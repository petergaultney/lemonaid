"""Which terminal a recorded lemon runs in, for code that only looks at terminals."""

import lemonaid.front_end.cmux.adapter
import lemonaid.front_end.tmux.adapter
import lemonaid.front_end.wezterm.adapter

from . import interface, openclaw_chat


def all_terminals() -> tuple[interface.Terminal, ...]:
    """In the order a caller is placed: a tmux session run inside cmux or WezTerm is tmux's."""
    return (
        lemonaid.front_end.tmux.adapter.terminal(),
        lemonaid.front_end.wezterm.adapter.terminal(),
        lemonaid.front_end.cmux.adapter.terminal(),
        openclaw_chat.terminal(),
    )


def named(name: str | None) -> interface.Terminal | None:
    """The terminal an inbox row's `switch_source` names, or None for one lemonaid doesn't know."""
    return next((each for each in all_terminals() if each.name == name), None)
