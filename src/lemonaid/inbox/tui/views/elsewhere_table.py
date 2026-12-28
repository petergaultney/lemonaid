"""A search's matches on the connected groves, each a lemon this machine can only look at."""

from textual.binding import Binding
from textual.message import Message
from textual.widgets.data_table import RowKey

from ....grove.tui.elsewhere import Elsewhere, Found
from ..tables.scroll_position import preserve_scroll
from ..tables.table import ClickToActTable


class ElsewhereTable(ClickToActTable):
    BINDINGS = [Binding("tab", "look", "Look around", show=False, priority=True)]

    class Look(Message):
        """Asks for a look around the row under the cursor."""

    def __init__(self, elsewhere: Elsewhere, *, id: str) -> None:
        super().__init__(id=id, show_header=False, cursor_type="row")
        self.elsewhere = elsewhere
        self._found: dict[str, Found] = {}
        self._drawn: list[tuple[str, str]] = []

    def on_mount(self) -> None:
        self.add_column("")

    @preserve_scroll
    def _fill(self, rows: list[tuple[str, Found]]) -> None:
        held = self._key(self.cursor_row)
        self.clear()
        for key, found in rows:
            self.add_row(found.line(), key=key)
        if self.row_count:
            at = next((i for i, (key, _) in enumerate(rows) if key == held), 0)
            self.move_cursor(row=at, scroll=False)

    def _key(self, row: int) -> str:
        return list(self._found)[row] if 0 <= row < len(self._found) else ""

    def refill(self, text: str) -> int:
        """Show the lemons elsewhere matching *text*, none without any; how many there are."""
        rows = [(f.id, f) for f in (self.elsewhere.find(text) if text else ())]
        drawn = [(key, found.line().markup) for key, found in rows]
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
        self.post_message(self.Look())
