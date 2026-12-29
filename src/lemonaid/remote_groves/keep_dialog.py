"""Asking what to do with another grove's lemon, tree or block, then in which group here."""

import typing as ty
from collections import abc

from textual import events
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Label, OptionList
from textual.widgets.option_list import Option

from ..inbox.tui import off_loop
from ..inbox.tui.edits import group_picker
from . import kept
from .find import Found
from .selections import Kind

_NO_GROUP = "\0no group"  # which no group can be called
Action = ty.Literal["open"] | Kind
# As the grove window's menu gives them (window/static/keep.js).
_MENUS: dict[Kind, dict[str, tuple[Action, str]]] = {
    "lemon": {"o": ("open", "Open its page"), "p": ("lemon", "Pull into one of your groups...")},
    "tree": {"f": ("tree", "Follow this tree in one of your groups...")},
    "block": {"f": ("block", "Follow this block in one of your groups...")},
}


class MenuScreen(ModalScreen[Action | None]):
    """What can be done with a lemon, a tree or a block, each by its letter."""

    DEFAULT_CSS = """
    MenuScreen { align: center middle; }
    MenuScreen > Vertical {
        width: 60; max-width: 100%; height: auto; padding: 1 2;
        background: $surface; border: thick $primary;
    }
    MenuScreen OptionList { height: auto; }
    """
    BINDINGS = [("escape,tab", "dismiss(None)", "Cancel")]

    def __init__(self, title: str, kind: Kind) -> None:
        super().__init__()
        self._title = title
        self._menu = _MENUS[kind]

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self._title, markup=False)
            yield OptionList(
                *(Option(f"{key}  {label}", id=key) for key, (_, label) in self._menu.items()),
                markup=False,
            )

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._menu[event.option.id or ""][0])

    def on_key(self, event: events.Key) -> None:
        if event.key in self._menu:
            event.stop()
            self.dismiss(self._menu[event.key][0])


class _PullPicker(group_picker.GroupPickerScreen):
    """The group picker, saying where "no group" is without that text matching what is typed."""

    def _choices(self, typed: str) -> list[tuple[str, str]]:
        return [
            (id, "no group (the packhouse, or block 0)" if id == _NO_GROUP else label)
            for id, label in super()._choices(typed)
        ]


def ask(screen: Screen, found: Found, kind: Kind, done: abc.Callable[[str], None]) -> None:
    """Ask over *screen* for a group, show *found* in it, and tell *done* what happened, or "" when
    cancelled."""
    app = screen.app
    if problem := kept.problem(found, kind):
        done(problem)
        return

    def with_group(name: str | None) -> None:
        if name is None:
            done("")
            return

        group = "" if name == _NO_GROUP else name
        off_loop.run(app, lambda: kept.choose(found, kind, group).said, done, done)

    def pick(names: list[str]) -> None:
        if app.screen is not screen:  # left while the names were read
            return

        app.push_screen(
            _PullPicker("Which of your groups should it go in?", [_NO_GROUP, *names]),
            with_group,
        )

    off_loop.run(app, kept.group_names, pick, done)
