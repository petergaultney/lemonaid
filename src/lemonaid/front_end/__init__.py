"""How lemonaid reaches the terminal, or chat room, a lemon runs in.

`interface` says what lemonaid asks of a front end, and `location` reads where a lemon
runs. `tmux`, `wezterm` and `cmux` each hold one terminal's integration, with its
`adapter` filling in the interface; `openclaw_chat` is an OpenClaw gateway's room. `pick` and
`terminals` choose among them.
"""

from . import interface, location, openclaw_chat, terminals

__all__ = ["interface", "location", "openclaw_chat", "terminals"]
