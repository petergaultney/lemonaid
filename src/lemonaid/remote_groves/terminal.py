"""What the terminal grove and inbox ask of the connected groves."""

from dataclasses import dataclass

from ..grove.tui.elsewhere import Elsewhere
from ..grove.window import control, links
from . import find, look, opening, snapshots


def _open_page(url: str) -> None:
    """In the grove window's process, which opens it as this machine's connection, else in the
    browser, a device of its own there."""
    try:
        control.send(f"page {url}")
    except OSError:
        links.open_link(url)


@dataclass(frozen=True)
class _Found(find.Found):
    def open(self) -> None:
        _open_page(self.page)

    def look(self) -> "look.LookScreen":
        return look.LookScreen(self, _open_page)


def _reached(found: find.Found) -> _Found:
    return _Found(found.remote, found.block, found.tree, found.lemon)


def _find(text: str) -> list[_Found]:
    return [_reached(each) for each in find.matching(snapshots.read(), text)]


def _show(channel: str) -> str:
    url, problem = opening.page(channel)
    if url:
        _open_page(url)
    return problem


def _look_at(channel: str) -> "look.LookScreen | None":
    grove, lemon = opening.there(channel)
    remote = next((r for r in snapshots.read() if r.connection.id == grove), None)
    found = find.on_channel(remote, lemon) if remote else None
    return _reached(found).look() if found else None


def elsewhere() -> Elsewhere:
    return Elsewhere(_find, _show, _look_at)
