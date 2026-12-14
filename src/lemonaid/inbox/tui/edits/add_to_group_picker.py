"""The dialog `+` opens: the group picker, listing the groups the inbox draws first."""

import dataclasses
import enum
from collections import abc

from rich.text import Text
from textual.binding import Binding
from textual.widgets import Input, Label, OptionList
from textual.widgets.option_list import Option

from .... import groups
from . import group_picker

_DIVIDER = "\0divider"  # the option id of the line above the inactive groups


def split(
    all_groups: abc.Sequence[groups.store.Group], drawn: abc.Container[str], lemon_id: str
) -> tuple[list[str], list[str]]:
    """The names of the groups `+` lists for *lemon_id*: (drawn, inactive), in *all_groups*' order.

    `+` lists each group with members that the lemon isn't in. *drawn* names the groups
    the inbox draws outside a search (see `sections.group_names_of`); the rest are inactive.
    """
    listed = [g.name for g in all_groups if g.members and lemon_id not in g.members]
    return [n for n in listed if n in drawn], [n for n in listed if n not in drawn]


class Kind(enum.StrEnum):
    DRAWN = "drawn"
    INACTIVE = "inactive"
    DIVIDER = "divider"
    NEW = "new"


@dataclasses.dataclass(frozen=True)
class Line:
    kind: Kind
    name: str = ""  # the group's name, or the typed name of a new one


def lines(
    drawn: abc.Sequence[str], inactive: abc.Sequence[str], typed: str, show_inactive: bool
) -> list[Line]:
    """The `+` picker's lines: drawn groups matching *typed*, then inactive ones, then a new one.

    Inactive groups are listed when typed text matches them, or with *show_inactive*, under
    a divider. A new group is offered only for typed text that no listed group is called exactly.
    """
    wanted = typed.strip()

    def matching(names: abc.Sequence[str]) -> list[str]:
        return [name for name in names if wanted.casefold() in name.casefold()]

    found = [Line(Kind.DRAWN, name) for name in matching(drawn)]
    if show_inactive or wanted:
        others = [Line(Kind.INACTIVE, name) for name in matching(inactive)]
        if show_inactive and others:
            found.append(Line(Kind.DIVIDER))
        found += others
    if wanted and wanted not in drawn and wanted not in inactive:
        found.append(Line(Kind.NEW, wanted))
    return found


class AddToGroupScreen(group_picker.GroupPickerScreen):
    """The group picker for `+`: groups the inbox draws, and with `Tab` or typing, the others.

    Dismisses with the group's name, or None on cancel. `show_inactive` is whether the
    inactive groups were shown when it closed.
    """

    SCOPED_CSS = False  # scoped to this class, the group picker's rules would match nothing
    BINDINGS = [Binding("tab", "toggle_inactive", "Show or hide inactive groups", priority=True)]

    def __init__(
        self,
        title: str,
        drawn: abc.Sequence[str],
        inactive: abc.Sequence[str],
        show_inactive: bool,
    ) -> None:
        super().__init__(title, ())
        self._drawn = tuple(drawn)
        self._inactive = tuple(inactive)
        self.show_inactive = show_inactive

    def _hint(self) -> str:
        if not self._inactive:
            return self.HINT
        if self.show_inactive:
            return f"Tab hides inactive groups\n{self.HINT}"
        count = len(self._inactive)
        return f"Tab shows {count} inactive group{'s' if count != 1 else ''}\n{self.HINT}"

    def _show(self, typed: str) -> None:
        options = self.query_one("#group-options", OptionList)
        options.clear_options()
        options.add_options(
            [
                _option(line)
                for line in lines(self._drawn, self._inactive, typed, self.show_inactive)
            ]
        )
        pickable = _enabled(options)
        options.highlighted = pickable[0] if pickable else None

    def on_mount(self) -> None:
        super().on_mount()
        self.query_one(".hint", Label).update(self._hint())

    def action_toggle_inactive(self) -> None:
        if not self._inactive:
            return

        self.show_inactive = not self.show_inactive
        self._show(self.query_one("#group-name", Input).value)
        self.query_one(".hint", Label).update(self._hint())

    def action_step(self, step: int) -> None:
        options = self.query_one("#group-options", OptionList)
        pickable = _enabled(options)
        if not pickable:
            return

        at = pickable.index(options.highlighted) if options.highlighted in pickable else 0
        options.highlighted = pickable[(at + step) % len(pickable)]


def _option(line: Line) -> Option:
    match line.kind:
        case Kind.DRAWN:
            return Option(line.name, id=line.name)
        case Kind.INACTIVE:
            return Option(Text(f"{line.name} (inactive)", style="dim"), id=line.name)
        case Kind.DIVIDER:
            return Option(Text("── inactive ──", style="dim"), id=_DIVIDER, disabled=True)
        case Kind.NEW:
            # the id the parent's `_pick` takes for "use the typed name"
            return Option(f"New group: {line.name}", id=group_picker.NEW)


def _enabled(options: OptionList) -> list[int]:
    return [i for i in range(options.option_count) if not options.get_option_at_index(i).disabled]
