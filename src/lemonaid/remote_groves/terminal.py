"""What the terminal grove and inbox ask of the connected groves."""

from dataclasses import dataclass

from ..grove.tui.elsewhere import Elsewhere
from ..grove.window import links
from . import find, look, opening, snapshots


@dataclass(frozen=True)
class _Found(find.Found):
    def open(self) -> None:
        links.open_link(self.page)

    def look(self) -> "look.LookScreen":
        return look.LookScreen(self, links.open_link)


def _reached(found: find.Found) -> _Found:
    return _Found(found.remote, found.block, found.tree, found.lemon)


def _find(text: str) -> list[_Found]:
    return [_reached(each) for each in find.matching(snapshots.read(), text)]


def _show(channel: str) -> str:
    url, problem = opening.page(channel)
    if url:
        links.open_link(url)
    return problem


def _look_at(channel: str) -> "look.LookScreen | None":
    grove, lemon = opening.there(channel)
    remote = next((r for r in snapshots.read() if r.connection.id == grove), None)
    found = find.on_channel(remote, lemon) if remote else None
    return _reached(found).look() if found else None


def elsewhere() -> Elsewhere:
    return Elsewhere(_find, _show, _look_at)
