"""The connected groves as the grove window's page and a phone's list search and draw them."""

import typing as ty
from typing import Any

from ..grove import as_json
from ..grove.source import embedding
from . import find, kept, selections, snapshots
from .embedded import Embedded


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


_UNCHOSEN = selections.Selection("", "lemon", "", "", "")  # nothing shows it here


class Seen(ty.TypedDict):
    """What the page showed when the user chose, by IDs its grove doesn't reuse."""

    chosen: list[str]  # its channel and Lemon-ID, or its tree's or block's first lemon's
    tree: str
    block: str


def listed(text: str) -> list[dict[str, Any]]:
    """The lemons elsewhere that match *text*, for a phone's list: each as it would be drawn once
    pulled in here, and what `keep` needs to pull it in. A lemon its grove shows from a third one
    is left out, since only its own grove can open it or let it be pulled in."""
    found = [f for f in find.matching(snapshots.read(), text) if not f.lemon.far] if text else []
    return [
        {
            "grove": each.remote.connection.id,
            "seen": Seen(
                chosen=[each.lemon.channel, each.lemon.lemon_id],
                tree=each.tree.uid,
                block=each.block.uid,
            ),
            "lemon": as_json.lemon(tree.lemons[0], tree),
        }
        for each in found
        for tree in embedding.trees([Embedded(each, _UNCHOSEN)])
    ]


_KINDS: tuple[selections.Kind, ...] = ty.get_args(selections.Kind)


def _chosen(id: str, seen: Seen) -> find.Found | None:
    """What was *seen*, or None when any of it is no longer so."""
    remote = next((r for r in snapshots.read() if r.connection.id == id), None)
    channel, lemon_id = seen["chosen"]
    found = find.on_channel(remote, channel) if remote else None
    if found is None or found.lemon.lemon_id != lemon_id:
        return None

    same = (found.tree.uid, found.block.uid) == (seen["tree"], seen["block"])
    return found if same else None


def offers(id: str, seen: Seen, kind: str) -> dict[str, Any]:
    """The groups here that what was *seen* of grove *id* can be shown in, or why it can't be."""
    if (found := _chosen(id, seen)) is None:
        return {"problem": kept.CHANGED}
    if kind not in _KINDS:
        return {"problem": f"can't follow a {kind}"}

    return {"problem": kept.problem(found, kind), "groups": kept.group_names()}


def keep(id: str, seen: Seen, kind: str, group: str) -> dict[str, Any]:
    """What was *said* of showing it here, and whether that was *done*."""
    if (found := _chosen(id, seen)) is None:
        return kept.Chosen(kept.CHANGED)._asdict()
    if kind not in _KINDS:
        return kept.Chosen(f"can't follow a {kind}")._asdict()

    return kept.choose(found, kind, group)._asdict()
