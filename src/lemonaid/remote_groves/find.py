"""Finding a lemon on any connected grove."""

from collections import abc
from dataclasses import dataclass

from rich.text import Text

from ..grove.draw import colors
from ..grove.model import Block, Lemon, Tree
from ..grove.tui import keys
from .snapshots import Remote


@dataclass(frozen=True)
class Found:
    remote: Remote
    block: Block
    tree: Tree
    lemon: Lemon

    @property
    def id(self) -> str:
        return f"{self.remote.connection.id}:{self.lemon.channel}"

    @property
    def page(self) -> str:
        return self.remote.connection.lemon_page(self.lemon.channel)

    @property
    def key(self) -> str:
        """What reaches it in its own grove, as `5.s1`."""
        return keys.names([self.block], self.remote.grove.arrangement).get(self.lemon.channel, "")

    @property
    def name(self) -> str:
        return self.lemon.brief_id or self.lemon.name or self.lemon.session

    @property
    def said(self) -> str:
        return f"{self.name} on {self.remote.name}"

    def line(self, key: str = "") -> Text:
        """Its grove, whether that is offline, and the lemon, by *key* or its key there."""
        lemon = self.lemon
        color = colors.fill(lemon.status) or colors.IDLE
        return Text.assemble(
            (self.remote.name, "bold"),
            (" offline" if self.remote.problem else "", colors.ALERT),
            "  ",
            (f"{key or self.key:<5}", colors.MUTED),
            (" ● ", color),
            (f"{lemon.emoji} " if lemon.emoji else ""),
            (self.name, "bold"),
            ("  " + lemon.name if lemon.name != self.name else ""),
            (f"  {lemon.status}" if lemon.status else "", color),
            (f"  {self.block.title} · {self.tree.label}", colors.MUTED),
        )


def matching(remotes: abc.Iterable[Remote], text: str) -> list[Found]:
    """The lemons a search for *text* finds on each grove in turn, as that grove's own search
    orders them; a bookmark is a terminal there, which nothing here can open."""
    return [
        Found(remote, match.block, match.tree, match.lemon)
        for remote in remotes
        for match in keys.matches(remote.grove.blocks, text)
        if not match.lemon.bookmark
    ]


def on_channel(remote: Remote, channel: str) -> Found | None:
    return next(
        (
            Found(remote, block, tree, lemon)
            for block in remote.grove.blocks
            for tree in block.trees
            for lemon in tree.lemons
            if lemon.channel == channel
        ),
        None,
    )


def again(remotes: abc.Iterable[Remote], found: Found) -> Found | None:
    """*found* as its grove now has it, or None when it has gone, moved to another tree or block, or
    another lemon has its channel."""
    remote = next((r for r in remotes if r.connection.id == found.remote.connection.id), None)
    now = on_channel(remote, found.lemon.channel) if remote else None
    return now if now and _ids(now) == _ids(found) else None


def _ids(found: Found) -> tuple[str, str, str]:
    return found.lemon.lemon_id, found.tree.uid, found.block.uid
