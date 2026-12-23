"""The pane of a Codex lemon whose thread is past Codex's IPC frame cap."""

import re

PANE = "thread too big to load"
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_OVERSIZED = re.compile(
    r"failed to read code-mode host hello:\s+code-mode IPC frame length\s+\d+\s+exceeds\s+\d+\s+bytes"
)


def shows(screen: str) -> bool:
    return _OVERSIZED.search(_ANSI.sub("", screen)) is not None
