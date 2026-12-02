"""Whether a harness's screen shows a turn that one Escape interrupts.

Claude says "esc to interrupt" in its footer, under the rule that closes its composer. Codex
says it in a "Working" line above its composer, with only blank lines between. The phrase can
also stand in conversation text or a draft, so it counts only in those places.
"""

import re

from . import screen_text

_MARKER = re.compile(r"\s*[\u276f\u203a]")  # Claude's and Codex's composer
_CLAUDE = "\u276f"
_RULE = re.compile(r"\s*\u2500")
_CLAUDE_HINT = re.compile(r"\u00b7\s*esc to interrupt\b", re.IGNORECASE)
_CODEX_WORKING = re.compile(r"\s*\S\s+Working\b.*\besc to interrupt\b", re.IGNORECASE)


def _claude_running(below: list[str]) -> bool:
    end = next((i for i, line in enumerate(below) if _RULE.match(line)), None)
    return end is not None and any(_CLAUDE_HINT.search(line) for line in below[end + 1 :])


def _codex_running(above: list[str]) -> bool:
    shown = next((line for line in reversed(above) if line.strip()), "")
    return bool(_CODEX_WORKING.match(shown))


def interruptible(screen: str) -> bool:
    """Whether the capture *screen*, plain or styled, shows a turn running."""
    lines = screen_text.visible(screen).splitlines()
    marked = [i for i, line in enumerate(lines) if _MARKER.match(line)]
    if not marked:
        return False

    at = marked[-1]
    if lines[at].lstrip().startswith(_CLAUDE):
        return _claude_running(lines[at + 1 :])

    return _codex_running(lines[:at])
