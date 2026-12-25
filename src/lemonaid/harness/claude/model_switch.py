"""Switching a Claude lemon's model through the picker its `/model` opens.

`/model <name>` would also save the model as the user's default for new sessions, so lemonaid
opens the picker and presses its key for this session only. Claude asks to confirm a switch that
loses a cached conversation. Between turns it records what it did in the transcript at once; during
one it does so when the turn ends, and until then says it only in a notice under its composer.
"""

import json
import re
import time
from pathlib import Path

from ...config import Config
from ...front_end import interface, screen_text
from ...inbox import db
from .. import model_picker
from ..models import Model, Switcher, plain

_TITLE = "Select model"
_CONFIRM = "Switch model?"
_THIS_SESSION = "s"
_TRIES = 100  # of model_picker.POLL_SECONDS
_SAID = re.compile(r"<local-command-stdout>(.*?)</local-command-stdout>", re.DOTALL)
_SET = re.compile(
    r"(?:Set model to|Kept model as) `?(.+?)`?(?: for this session only| and saved\b|$)"
)
_RULE = re.compile(r"\s*\u2500")


def _size(transcript: Path) -> int:
    try:
        return transcript.stat().st_size
    except OSError:
        return 0


def said(transcript: Path, since: int) -> str:
    """What Claude recorded a command printing after byte *since*, or ""."""
    try:
        with transcript.open("rb") as file:
            file.seek(since)
            lines = file.read().splitlines()
    except OSError:
        return ""

    for line in lines:
        try:
            content = json.loads(line).get("message", {}).get("content")
        except (ValueError, AttributeError):
            continue
        if isinstance(content, str) and (found := _SAID.search(content)):
            return found[1].strip()

    return ""


def _noticed(screen: str) -> str:
    """The notice under the composer, where conversation text can't stand, or ""."""
    lines = screen_text.visible(screen).splitlines()
    end = max((i for i, line in enumerate(lines) if _RULE.match(line)), default=len(lines))
    return next((line.strip() for line in lines[end + 1 :] if _SET.search(line)), "")


def _took(told: str, model: Model) -> bool:
    """Whether *told* says Claude set *model*, or kept it. It names the model `default` stands for, which the
    picker says at the start of that line's description."""
    found = _SET.search(told)
    named = model.about.partition(" \u00b7 ")[0] if model.name == "default" else model.label
    return bool(found) and plain(found[1]) == plain(named)


def _confirmed(keys: model_picker.Keys, transcript: Path, since: int, model: Model) -> str:
    asked = False
    for _ in range(_TRIES):
        screen = keys.screen()
        if (told := said(transcript, since)) or _took(_noticed(screen), model):
            return "" if not told or _took(told, model) else f"Claude didn't switch: {told}"

        at = model_picker.at(screen, _CONFIRM)
        if at and not asked and at.label.startswith("Yes"):
            asked = True
            if why := keys.press("Enter"):
                return why

        time.sleep(model_picker.POLL_SECONDS)
    return "lemonaid couldn't confirm that Claude switched; look at its terminal"


def switch(
    row: db.Notification, model: Model, end: interface.FrontEnd | None, config: Config
) -> str:
    transcript = Path(str(row.metadata.get("transcript_path") or ""))
    since = _size(transcript)
    keys = model_picker.opened(row, end, config, _TITLE)
    if isinstance(keys, str):
        return keys

    why = (
        model_picker.move_to(keys, _TITLE, model.label)
        or keys.press(_THIS_SESSION)
        or _confirmed(keys, transcript, since, model)
    )
    if why:
        model_picker.close(keys, (_CONFIRM, _TITLE))
    return why


SWITCHER = Switcher("Claude", switch)
