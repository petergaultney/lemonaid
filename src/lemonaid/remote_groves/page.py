"""The connected groves as the grove window's page searches and draws them."""

from typing import Any

from . import find, snapshots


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
