"""The commands a lemon's page offers as you type `/`, from its harness on this machine.

Asking a harness takes from a fraction of a second (Claude, the gateway) to a few (Codex's app
server), so each answer is kept a few minutes for every lemon that would get the same one.
"""

import threading
import time

from .. import slash
from ..front_end import location, pick, reach
from ..harness.models import Model
from ..inbox import db
from . import harness_pages

KEEP_SECONDS = 300.0

_kept: dict[tuple[str, str], tuple[float, list[slash.entry.Command]]] = {}
_lock = threading.Lock()


def _keyed(row: db.Notification) -> tuple[str, str]:
    """What the lemon's commands are kept by: lemons of one harness in one directory get the same."""
    page = harness_pages.of(row.channel)
    return page.name, page.commands_kept_by(row)


def _read(row: db.Notification, fresh: bool = False) -> list[slash.entry.Command]:
    """What *row*'s harness lists, kept from a few minutes ago unless *fresh*. Raises OSError."""
    key, now = _keyed(row), time.monotonic()
    with _lock:
        kept = _kept.get(key)
    if kept and not fresh and now - kept[0] < KEEP_SECONDS:
        return kept[1]

    found = harness_pages.of(row.channel).commands(key[1])
    with _lock:
        _kept[key] = (now, found)
    return found


def models(row: db.Notification, fresh: bool = False) -> tuple[Model, ...]:
    """The models *row*'s harness offers. Raises OSError when it can't say."""
    return next((each.choices for each in _read(row, fresh) if each.choices), ())


def of(channel: str) -> dict:
    """{commands, problem}: the commands the lemon on *channel* takes, each as `Command` fields."""
    with db.connect() as conn:
        row = db.get_by_channel(conn, channel, unread_only=False)
    if row is None:
        return {"commands": [], "problem": f"No live lemon on {channel}"}

    if reach.why_not(row, pick.named(location.of(row.metadata, row.switch_source).front_end)):
        return {"commands": [], "problem": ""}

    try:
        found = _read(row)
    except OSError as error:
        return {"commands": [], "problem": str(error)}

    return {
        "commands": [
            {**each._asdict(), "choices": [model._asdict() for model in each.choices]}
            for each in found
        ],
        "problem": "",
    }
