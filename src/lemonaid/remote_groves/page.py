"""The connected groves as the grove window's page searches and draws them."""

import typing as ty
from typing import Any

from . import find, kept, snapshots


def search(text: str) -> list[dict[str, Any]]:
    """The lemons elsewhere that match *text*, each with its page and its place on its own grove."""
    return [
        {
            "grove": found.remote.connection.id,
            "groveName": found.remote.name,
            "offline": found.remote.problem,
            "digit": found.block.digit,
            "key": found.tree.key,
            "typed": found.key,
            "channel": found.lemon.channel,
            "name": found.name,
            "about": found.lemon.name if found.lemon.name != found.name else "",
            "emoji": found.lemon.emoji,
            "status": found.lemon.status,
            "block": found.block.title,
            "tree": found.tree.label,
            "url": found.page,
        }
        for found in (find.matching(snapshots.read(), text) if text else ())
    ]


def grove(id: str) -> dict[str, Any] | None:
    """A connected grove as its own page draws it, with what to call it and why it is offline."""
    for remote in snapshots.read():
        if remote.connection.id == id:
            return {
                "name": remote.name,
                "offline": remote.problem,
                "heard": remote.heard,
                "page": remote.connection.lemon_page(""),
                "data": remote.data,
            }

    return None


class Seen(ty.TypedDict):
    """What the page showed when the user chose, by IDs its grove doesn't reuse."""

    chosen: list[str]  # its channel and Lemon-ID
    selected: list[list[str]]  # the same of each lemon selected
    tree: str
    block: str


_CHANGED = "that has changed on its grove: look again, then choose"


def _chosen(id: str, seen: Seen) -> tuple[find.Found, list[find.Found]] | None:
    """What was *seen*, or None when any of it is no longer so."""
    remote = next((r for r in snapshots.read() if r.connection.id == id), None)
    if remote is None:
        return None

    found = [
        f
        for channel, lemon_id in (seen["chosen"], *seen["selected"])
        if (f := find.on_channel(remote, channel)) and f.lemon.lemon_id == lemon_id
    ]
    if len(found) != 1 + len(seen["selected"]):
        return None

    if (found[0].tree.uid, found[0].block.uid) != (seen["tree"], seen["block"]):
        return None

    return found[0], found[1:]


def offers(id: str, seen: Seen) -> dict[str, Any]:
    """What can be shown here for what was *seen* of grove *id*, and the groups for it."""
    if (chosen := _chosen(id, seen)) is None:
        return {"problem": _CHANGED}

    return {
        "problem": "",
        "title": f"{chosen[0].said}: keep it here",
        "offers": [list(offer) for offer in kept.offers(*chosen)],
        "groups": kept.group_names(),
    }


def keep(id: str, seen: Seen, kind: str, group: str) -> str:
    if (chosen := _chosen(id, seen)) is None:
        return _CHANGED

    offered = next((o.kind for o in kept.offers(*chosen) if o.kind == kind), None)
    return kept.choose(*chosen, offered, group) if offered else f"can't follow a {kind}"
