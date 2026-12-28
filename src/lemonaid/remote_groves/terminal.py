"""What the terminal grove and inbox ask of the connected groves."""

from dataclasses import dataclass

from ..grove.tui.elsewhere import Elsewhere
from ..grove.window import links
from . import find, look, snapshots


@dataclass(frozen=True)
class _Found(find.Found):
    def open(self) -> None:
        links.open_link(self.page)

    def look(self) -> "look.LookScreen":
        return look.LookScreen(self, links.open_link)


def _find(text: str) -> list[_Found]:
    return [
        _Found(each.remote, each.block, each.tree, each.lemon)
        for each in find.matching(snapshots.read(), text)
    ]


def elsewhere() -> Elsewhere:
    return Elsewhere(_find)
