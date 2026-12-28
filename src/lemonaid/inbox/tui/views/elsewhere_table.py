"""Lemons on the connected groves: those kept here in no group, or a search's matches. This machine can only
look at them, open their pages and stop showing them."""

from collections import abc

from rich.text import Text
from textual.binding import Binding
from textual.message import Message
from textual.widgets.data_table import RowKey

from ....grove.tui.elsewhere import Elsewhere, Found
from ..tables.scroll_position import preserve_scroll
from ..tables.table import ClickToActTable


class ElsewhereTable(ClickToActTable):
    BINDINGS = [
        Binding("tab", "look", "Look around", show=False, priority=True),
        Binding("x", "remove", "Remove from this view", show=False, priority=True),
    ]

    class Look(Message):
        """Asks for a look around *found*."""

        def __init__(self, found: Found) -> None:
            super().__init__()
            self.found = found

    class Remove(Message):
        """Asks to stop showing *found*."""

        def __init__(self, found: Found) -> None:
            super().__init__()
            self.found = found

    def __init__(self, elsewhere: Elsewhere, *, id: str) -> None:
        super().__init__(id=id, show_header=False, cursor_type="row")
        self.elsewhere = elsewhere
        self._found: dict[str, Found] = {}
        self._drawn: list[tuple[str, str]] = []
        self._keys: dict[str, str] = {}  # what reaches each in this grove

    def on_mount(self) -> None:
        self.add_column("")

    @preserve_scroll
    def _fill(self, rows: list[tuple[str, Found]]) -> None:
        held = self._key(self.cursor_row)
        self.clear()
        for key, found in rows:
            self.add_row(self._line(key, found), key=key)
        if self.row_count:
            at = next((i for i, (key, _) in enumerate(rows) if key == held), 0)
            self.move_cursor(row=at, scroll=False)

    def _line(self, id: str, found: Found) -> Text:
        return found.line(self._keys.get(id, ""))

    def _key(self, row: int) -> str:
        return list(self._found)[row] if 0 <= row < len(self._found) else ""

    def refill(self, found: abc.Iterable[Found], keys: abc.Mapping[str, str] = {}) -> int:
        """Show each of *found*, by its key in *keys* if it has one; how many there are."""
        rows = [(f.id, f) for f in found]
        self._keys = dict(keys)
        drawn = [(key, self._line(key, found).markup) for key, found in rows]
        if drawn != self._drawn:
            self._fill(rows)
            self._drawn = drawn
        self._found = dict(rows)
        self.display = bool(rows)
        return len(rows)

    def named(self, key: RowKey | None) -> Found | None:
        """What a row's key names."""
        return self._found.get(str(key.value)) if key else None

    def chosen(self) -> Found | None:
        return self._found.get(self._key(self.cursor_row))

    def holds(self, found: Found) -> bool:
        return found.id in self._found

    def action_look(self) -> None:
        if found := self.chosen():
            self.post_message(self.Look(found))

    def action_remove(self) -> None:
        if found := self.chosen():
            self.post_message(self.Remove(found))
