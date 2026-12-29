"""The channel a connected grove's lemon goes by here, and the page it names."""

import typing as ty
import urllib.parse

from ..grove.model import FAR
from . import connections, snapshots

_GONE = "gone:"


def channel(grove: str, there: str) -> str:
    return f"{FAR}{grove}:{there}"


def gone_channel(grove: str, kind: str, target: str) -> str:
    """For what was chosen and its grove no longer has, which has no page."""
    return channel(grove, f"{_GONE}{kind}:{target}")


def there(channel: str) -> tuple[str, str]:
    """The grove a channel here is of, and the lemon's channel on it."""
    grove, _, lemon = channel.removeprefix(FAR).partition(":")
    return grove, lemon


def is_far(channel: str) -> bool:
    return channel.startswith(FAR)


def page(channel: str) -> tuple[str, str]:
    """The address of the lemon's page on its own stand, else why it has none."""
    grove, lemon = there(channel)
    connection = next((c for c in connections.listed() if c.id == grove), None)
    if connection is None:
        return "", "that grove is no longer connected"
    if lemon.startswith(_GONE):
        return "", f"{snapshots.name(connection)} no longer has it"
    return connection.lemon_page(lemon), ""


def visit(asked: str) -> dict[str, ty.Any]:
    """Where a device other than this one can open *asked*, a lemon's page on a connected grove or
    its channel here: its addresses, best first, and its channel here; or the problem."""
    url, problem = page(asked) if is_far(asked) else (asked, "")
    for each in connections.listed():
        if url.startswith(f"{each.url}/"):
            there = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("channel", [""])[0]
            also = [each.also + url.removeprefix(each.url)] if each.also else []
            return {"pages": [*also, url], "channel": channel(each.id, there), "problem": ""}

    return {"pages": [], "channel": "", "problem": problem or "that grove is no longer connected"}
