"""What a harness's composer holds, read from a styled capture of its terminal.

Claude draws its composer between two rules, a heavy angle (U+276F) starting its first line.
Codex draws a single angle (U+203A) and a short footer under the composer, set off by a blank
line or, in some Codex layouts, by the same two rules Claude draws.
Both also mark past prompts and dialog choices with the same character, so the composer is the
last marked line, and only when it has the shape of one; anything else reads as no composer,
which keeps lemonaid from typing into it.
"""

import re
from collections import abc

from . import screen_text

_CLAUDE = "\u276f"
_MARKED = re.compile(r"\s*([\u276f\u203a])\s?(.*)")
_CHOICE = re.compile(r"\s*\d+\.\s")
_RULE = re.compile(r"\s*\u2500")
_INDENT = "  "  # a continuation line's, under the marker and its space
_FOOTER_LINES = 4  # at most, under Codex's composer


def _blank(line: str) -> bool:
    return not line.strip()


def _claude_box(above: str, below: abc.Sequence[str]) -> list[str] | None:
    """The continuation lines of a Claude composer, which has a rule above and one below."""
    if not _RULE.match(above):
        return None

    end = next((i for i, line in enumerate(below) if _RULE.match(line)), None)
    return None if end is None else list(below[:end])


def _codex_ruled_box(above: str, below: abc.Sequence[str]) -> list[str] | None:
    """The continuation lines of a Codex composer between two rules. The closing rule is the last
    line that is a whole rule as wide as the opening one, so a separator pasted into the draft
    stays in it, and only a short footer may stand under it."""
    ends = [i for i, line in enumerate(below) if line.strip() == above.strip()]
    if not ends or len(below) - ends[-1] - 1 > _FOOTER_LINES:
        return None

    return list(below[: ends[-1]])


def _codex_box(first: str, below: abc.Sequence[str]) -> list[str] | None:
    """The continuation lines of a Codex composer: everything above the last blank line, under
    which only its footer may stand. A draft may hold blank lines of its own."""
    if _CHOICE.match(first):
        return None  # a dialog's numbered choice

    shown = list(below)
    while shown and _blank(shown[-1]):
        shown.pop()
    if not shown:
        return []

    gap = max((i for i, line in enumerate(shown) if _blank(line)), default=None)
    if gap is None or len(shown) - gap - 1 > _FOOTER_LINES:
        return None  # text with no footer under it, or a past prompt with the conversation

    return shown[:gap]


def draft(screen: str) -> str | None:
    """The text typed into the composer *screen* shows, "" when it is empty, or None when no
    composer can be told apart: a dialog's choices, or no marked line at the bottom.

    A line the terminal wrapped comes back as two lines; faint placeholders and suggestions
    are not typed text and are left out.
    """
    drawn = screen_text.visible(screen).splitlines()  # the layout, footers and hints included
    lines = screen_text.visible(screen, keep_faint=False).splitlines()
    marked = [(i, found) for i, line in enumerate(lines) if (found := _MARKED.fullmatch(line))]
    if not marked:
        return None

    at, found = marked[-1]
    above, below = drawn[at - 1] if at else "", drawn[at + 1 :]
    if found[1] == _CLAUDE:
        box = _claude_box(above, below)
    elif _RULE.match(above) and not _CHOICE.match(found[2]):
        box = _codex_ruled_box(above, below)
    else:
        box = _codex_box(found[2], below)
    if box is None:
        return None

    typed = [found[2]] + [line.removeprefix(_INDENT) for line in lines[at + 1 : at + 1 + len(box)]]
    return "\n".join(line.rstrip() for line in typed).strip()
