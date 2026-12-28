"""Asking how to show another grove's lemon here, then in which group."""

from collections import abc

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

_NO_GROUP = "no group"


class _KindScreen(ModalScreen[str | None]):
    DEFAULT_CSS = """
    _KindScreen { align: center middle; }
    _KindScreen > Vertical {
        width: 70; max-width: 100%; height: auto; padding: 1 2;
        background: $surface; border: thick $primary;
    }
    _KindScreen OptionList { height: auto; }
    """
    BINDINGS = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, title: str, offers: abc.Sequence[kept.Offer]) -> None:
        super().__init__()
        self._title = title
        self._offers = offers

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self._title, markup=False)
            yield OptionList(
                *(
                    Option(
                        o.label + (f"\n  {o.problem}" if o.problem else ""),
                        id=o.kind,
                        disabled=bool(o.problem),
                    )
                    for o in self._offers
                ),
                markup=False,
            )

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)


def ask(
    screen: Screen, chosen: Found, selected: abc.Sequence[Found], done: abc.Callable[[str], None]
) -> None:
    """Ask over *screen*, and tell *done* what happened, or "" when cancelled."""
    app = screen.app
    offers = kept.offers(chosen, selected)

    def with_kind(answer: str | None) -> None:
        if answer is None:
            done("")
            return

        kind: Kind = next(o.kind for o in offers if o.kind == answer)

        def with_group(name: str | None) -> None:
            if name is None:
                done("")
                return

            group = "" if name == _NO_GROUP else name
            off_loop.run(app, lambda: kept.choose(chosen, selected, kind, group), done, done)

        def pick(names: list[str]) -> None:
            if app.screen is not screen:  # left while the names were read
                return

            app.push_screen(
                group_picker.GroupPickerScreen("Show it in which group here?", [_NO_GROUP, *names]),
                with_group,
            )

        off_loop.run(app, kept.group_names, pick, done)

    app.push_screen(_KindScreen(f"{chosen.said}: keep it here", offers), with_kind)
