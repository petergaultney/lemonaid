"""Switching a lemon's model from its page, to one its harness lists."""

import threading

from ..config import Config
from ..front_end import location, pick, reach
from ..harness import models, switchers
from ..inbox import db
from . import commands

BUSY = "another switch of this lemon's model is under way"

_switching: set[str] = set()  # channels
_switching_lock = threading.Lock()


def _listed(model: models.Model) -> str:
    """An alias such as `opus` doesn't say which model it stands for now."""
    alias = model.resolved and model.resolved != model.name
    return f"{model.name} ({model.resolved})" if alias else model.name


def switching(channel: str) -> bool:
    with _switching_lock:
        return channel in _switching


def _wanted(row: db.Notification, name: str, harness: str) -> models.Model | str:
    """The model *name* names, or why there is none. A list that lacks it may be minutes old, so
    the harness is asked again."""
    offered: tuple[models.Model, ...] = ()
    for fresh in (False, True):
        try:
            offered = commands.models(row, fresh)
        except OSError as error:
            return f"{harness} couldn't list its models: {error}"

        if found := models.named(name, offered):
            return found

        if offered and not name:
            break

    if not offered:
        return f"{harness} listed no models; try again"

    takes = f"{harness} takes {', '.join(map(_listed, offered))}"
    return f"no model named {name}; {takes}" if name else f"which model? {takes}"


def _switched(row: db.Notification, name: str, config: Config) -> tuple[str, str]:
    switcher = switchers.of(row.channel)
    if switcher is None:
        return "lemonaid can't switch this lemon's model", ""

    end = pick.named(location.of(row.metadata, row.switch_source).front_end)
    if why := reach.why_not(row, end):
        return why, ""

    model = _wanted(row, name, switcher.name)
    if isinstance(model, str):
        return model, ""

    if why := switcher.switch(row, model, end, config):
        return why, ""

    effort = f" at {model.effort} effort" if model.effort else ""
    return "", f"{model.label}{effort} from its next turn"


def switch(channel: str, name: str, config: Config) -> dict:
    """{problem, said}: why the lemon on *channel* keeps its model, or what it switched to."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return {"problem": f"No live lemon on {channel}", "said": ""}

    with _switching_lock:
        if channel in _switching:
            return {"problem": BUSY, "said": ""}

        _switching.add(channel)
    try:
        problem, said = _switched(row, name.strip(), config)
    finally:
        with _switching_lock:
            _switching.discard(channel)
    return {"problem": problem, "said": said}
