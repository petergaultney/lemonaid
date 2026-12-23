"""The pane of a Codex lemon whose thread is past Codex's IPC frame cap."""

import re

PANE = "thread too big to load"
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_WORDS = (
    "failed",
    "to",
    "read",
    "code-mode",
    "host",
    "hello:",
    "code-mode",
    "IPC",
    "frame",
    "length",
    r"\d+",
    "exceeds",
    r"\d+",
    "bytes",
)
_OVERSIZED = re.compile(r"\s+".join(_WORDS))


def shows(screen: str) -> bool:
    return _OVERSIZED.search(_ANSI.sub("", screen)) is not None
