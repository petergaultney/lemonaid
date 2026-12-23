"""The pane error a Codex lemon shows once its thread outgrows Codex's IPC frame cap."""

import re

PANE = "thread too big to load"

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_OVERSIZED = re.compile(r"code-mode IPC frame length .*exceeds")


def shows(screen: str) -> bool:
    return _OVERSIZED.search(_ANSI.sub("", screen)) is not None
