"""How lemonaid reaches the terminal, or chat room, a lemon runs in.

`interface` says what lemonaid asks of a front end, and `location` reads where a lemon
runs. `tmux`, `wezterm` and `cmux` each hold one terminal's integration, with its
`adapter` filling in the interface; `chat` is an OpenClaw gateway's room. `pick` and
`terminals` choose among them.
"""

from . import chat, interface, location, terminals

__all__ = ["chat", "interface", "location", "terminals"]
