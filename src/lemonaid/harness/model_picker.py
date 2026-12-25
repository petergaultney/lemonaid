"""Choosing a model in the picker a harness's `/model` opens in its terminal.

Claude and Codex both draw a title, then one numbered line per model with an angle before the one
the arrow keys are on. Claude folds its older models under a "More models" line, and mid-turn it
leaves its empty composer on screen under the picker.
"""

import re
import time
import typing as ty
from collections import abc

from ..config import Config
from ..front_end import composer, interface, screen_text
from ..inbox import db
from . import models

POLL_SECONDS = 0.1
_OPEN_TRIES = 50  # of POLL_SECONDS
_REDRAW_TRIES = 10
_MOST_KEYS = 80
_FOLDED = "\u25b8"
_AT = re.compile(r"\s*[\u276f\u203a]\s+(?:(\d+\.|[\u25b8\u25be])\s+)?(\S.*)")
_LEAVE = re.compile(r"\besc (?:back|to cancel)$", re.IGNORECASE)
CANT = "lemonaid can't switch a model in this lemon's terminal; type /model there"


class Row(ty.NamedTuple):
    mark: str  # its number, the triangle of a line that folds others, or "" (Codex's after 9)
    label: str


class Keys(ty.NamedTuple):
    screen: abc.Callable[[], str]
    press: abc.Callable[[str], str]  # one key as tmux names it; why it couldn't, or ""


def _picker(screen: str, title: str) -> list[str]:
    """The lines of the picker titled *title*, or none when *screen* doesn't show it. It is the last
    thing on screen, or stands right over the composer, so one quoted in the conversation isn't it."""
    lines = screen_text.visible(screen).splitlines()
    titled = [
        i
        for i, line in enumerate(lines)
        if line.strip().startswith(title) and not composer.opens(line)  # a session's own title
    ]
    top = titled[-1] if titled else None
    if top is None:
        return []

    end = next((i for i in range(top + 1, len(lines)) if composer.opens(lines[i])), len(lines))
    shown = [line for line in lines[top + 1 : end] if line.strip()]
    footer = " ".join(line.strip() for line in shown[-2:])  # a narrow terminal wraps it
    return shown if _LEAVE.search(footer) else []


def at(screen: str, title: str) -> Row | None:
    """The line the arrow keys are on in the picker titled *title*, or None when *screen* doesn't
    show that picker."""
    found = next((m for line in _picker(screen, title) if (m := _AT.fullmatch(line))), None)
    return Row(found[1] or "", re.split(r"\s{2,}", found[2].strip())[0]) if found else None


def wait(keys: Keys, title: str) -> bool:
    """Whether the picker titled *title* shows, once it has had time to."""
    for _ in range(_OPEN_TRIES):
        if at(keys.screen(), title):
            return True

        time.sleep(POLL_SECONDS)
    return False


def _moved(keys: Keys, title: str, before: Row) -> None:
    for _ in range(_REDRAW_TRIES):
        time.sleep(POLL_SECONDS)
        if at(keys.screen(), title) != before:
            return


def move_to(keys: Keys, title: str, label: str) -> str:
    """Move the picker to *label*, opening a folded line on the way. Returns why not, or ""."""
    seen: set[Row] = set()
    for _ in range(_MOST_KEYS):
        now = at(keys.screen(), title)
        if now is None:
            return f"its terminal stopped showing {title!r}"

        if models.plain(now.label) == models.plain(label):
            return ""

        if now in seen:
            break

        seen.add(now)
        if why := keys.press("Enter" if now.mark == _FOLDED else "Down"):
            return why

        _moved(keys, title, now)
    return f"its /model picker doesn't offer {label}"


def close(keys: Keys, titles: abc.Iterable[str]) -> None:
    """Leave whichever of the pickers titled *titles* shows, the innermost first. Escape stops a
    turn when no picker is there to take it, so each goes only to a picker seen since the last one
    was seen to close; one slow to close is left open."""
    for title in titles:
        if at(keys.screen(), title) is None:
            continue

        if keys.press("Escape"):
            return

        for _ in range(_OPEN_TRIES):
            time.sleep(POLL_SECONDS)
            if at(keys.screen(), title) is None:
                break
        else:
            return


def opened(
    row: db.Notification, end: interface.FrontEnd | None, config: Config, title: str
) -> Keys | str:
    """The terminal with the `/model` picker titled *title* open in it, or why it isn't."""
    if end is None or not (end.prompt and end.screen and end.press):
        return CANT

    screen, press = end.screen, end.press
    keys = Keys(lambda: screen(row) or "", lambda key: press(row, [interface.Press(key)]))
    if why := end.prompt(row, config, "/model"):
        return why

    if wait(keys, title):
        return keys

    if end.draft and end.clear_draft and end.draft(row) == "/model":
        end.clear_draft(row)
    return "its terminal didn't open the /model picker; try again when it is idle"
