"""Lemons on other groves, listed under a search of this one."""

import typing as ty
from collections import abc

from rich.text import Text
from textual.screen import Screen
from textual.widgets import Static

from . import keys

LOOK_KEY = "tab"
_ROWS = 8


class Found(ty.Protocol):
    @property
    def id(self) -> str:
        """The lemon's own, on its grove, whatever place it has in a list."""
        ...

    @property
    def said(self) -> str:
        """The lemon and its grove, as `SageWise on Orchard`."""
        ...

    def line(self, key: str = "") -> Text: ...  # *key* is what reaches it here

    def open(self) -> None:
        """Its page."""
        ...

    def look(self) -> Screen[bool]:
        """Its block; True once it opened a lemon's page."""
        ...


class Elsewhere(ty.NamedTuple):
    find: abc.Callable[[str], abc.Sequence[Found]]  # for a search's text
    # For one shown among this grove's own, by its channel here
    show: abc.Callable[[str], str]  # opens its page, or says why not
    look_at: abc.Callable[[str], Screen[bool] | None]


class Search(ty.NamedTuple):
    """A search of this grove, whose matches come first, and of the others."""

    here: int  # matches on this grove
    elsewhere: abc.Sequence[Found]
    at: int  # the chosen one, counted through both, or -1 once it has gone

    @property
    def chosen(self) -> int | None:
        """Which of *elsewhere* is chosen, if one is."""
        return self.at - self.here if self.elsewhere and self.at >= self.here else None

    @property
    def chosen_id(self) -> str:
        return "" if self.chosen is None else self.elsewhere[self.chosen].id

    def moved(self, by: int) -> int:
        at = 0 if self.at < 0 and by < 0 else self.at
        return (at + by) % max(1, self.here + len(self.elsewhere))


NONE = Search(0, (), 0)


def search(where: keys.Where, here: int, elsewhere: Elsewhere | None, held: str = "") -> Search:
    """Nothing is found elsewhere outside a search, or in select mode, whose edits are this
    grove's. The chosen one is *held*, a `Found.id`, wherever it is now, else the one at
    *where*'s place."""
    text = "" if where.selecting else where.search or ""
    found = elsewhere.find(text) if elsewhere and text else ()
    if held:
        at = next((here + i for i, each in enumerate(found) if each.id == held), -1)
    else:
        at = where.chosen % max(1, here + len(found))
    return Search(here, found, at)


def prompt(text: str, found: Search) -> str:
    if found.chosen is None:
        return f"/{text}  that lemon has gone · ↑↓ choose another · esc cancels"

    return (
        f"/{text}  {found.at + 1} of {found.here + len(found.elsewhere)}"
        f" · {found.elsewhere[found.chosen].said}"
        " · enter opens its page · tab shows its block · ↑↓ choose · esc cancels"
    )


class Panel(Static):
    DEFAULT_CSS = """
    Panel {
        layer: overlay;
        dock: bottom;
        offset: 0 -1;
        width: 100%;
        height: auto;
        padding: 0 1;
        background: #161b24;
        color: #e6ebf2;
        text-wrap: nowrap;
        text-overflow: ellipsis;
        display: none;
    }
    """

    def show(self, found: Search) -> None:
        self.display = bool(found.elsewhere)
        if not self.display:
            return

        first = max(0, (found.chosen or 0) - _ROWS + 1)
        count = len(found.elsewhere)
        lines = [Text(f"On other groves · {count} match{'es' * (count > 1)}", style="#7c8696")]
        for i, each in enumerate(found.elsewhere[first : first + _ROWS], first):
            chosen = i == found.chosen
            line = Text("▸ " if chosen else "  ", style="bold #f2d94e") + each.line()
            line.stylize("on #2d3442" if chosen else "")
            lines.append(line)
        self.update(Text("\n").join(lines))
