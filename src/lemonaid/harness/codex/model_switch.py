"""Switching a Codex lemon's model: through the shared daemon that runs its thread, or, for a lemon
that runs its own Codex server, which nothing else can reach, through the picker its `/model` opens.

Either way the model comes with its default reasoning effort, as Codex's picker suggests: the
effort the lemon had may be one the new model doesn't take.
"""

import json
import time
from pathlib import Path

from ...config import Config
from ...front_end import interface
from ...inbox import db
from ...launch import codex_hosted_stop
from .. import model_picker
from ..models import Model, Switcher
from . import channels, daemon, location

_TITLE = "Select Model and Effort"
_EFFORT = "Select Reasoning Level"
_THIS_SESSION = "s"
_TRIES = 50  # of model_picker.POLL_SECONDS


def _size(rollout: Path) -> int:
    try:
        return rollout.stat().st_size
    except OSError:
        return 0


def applied(rollout: Path, since: int) -> str:
    """The model Codex last recorded applying to the thread after byte *since*, or ""."""
    try:
        with rollout.open("rb") as file:
            file.seek(since)
            lines = file.read().splitlines()
    except OSError:
        return ""

    for line in reversed(lines):
        try:
            payload = json.loads(line)["payload"]
            if payload["type"] == "thread_settings_applied":
                return str(payload["thread_settings"]["model"])
        except (ValueError, KeyError, TypeError):
            continue
    return ""


def _recorded(rollout: Path, since: int, model: Model) -> str:
    for _ in range(_TRIES):
        if applied(rollout, since) == model.name:
            return ""

        time.sleep(model_picker.POLL_SECONDS)
    return "Codex hasn't recorded the switch; look at its terminal"


def _picked(
    row: db.Notification, model: Model, end: interface.FrontEnd | None, config: Config
) -> str:
    rollout = Path(str(row.metadata.get("session_path") or ""))
    since = _size(rollout)
    keys = model_picker.opened(row, end, config, _TITLE)
    if isinstance(keys, str):
        return keys

    why = model_picker.move_to(keys, _TITLE, model.label) or keys.press("Enter")
    if not why and not model_picker.wait(keys, _EFFORT):
        why = "its terminal didn't ask for a reasoning level"
    why = why or keys.press(_THIS_SESSION) or _recorded(rollout, since, model)
    if why:
        model_picker.close(keys, (_EFFORT, _TITLE))
    return why


def switch(
    row: db.Notification, model: Model, end: interface.FrontEnd | None, config: Config
) -> str:
    if row.metadata.get(location.DAEMON_KEY) is not True:
        return _picked(row, model, end, config)

    thread = channels.thread(row.channel)
    try:
        daemon.set_model(codex_hosted_stop.find([row])[thread], thread, model.name, model.effort)
    except daemon.Unreachable as error:
        return str(error)

    return ""


SWITCHER = Switcher("Codex", switch)
