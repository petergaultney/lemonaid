"""The inbox's main table, where a row can also be another grove's lemon."""

from collections import abc

from textual.binding import Binding
from textual.widgets.data_table import RowKey

from ....remote_groves.embedded import Embedded, Gone
from ..views.elsewhere_table import ElsewhereTable
from . import row_keys
from .table import ClickToActTable

_EMBEDDED_ONLY = {"look", "remove"}


class InboxTable(ClickToActTable):
    BINDINGS = [
        Binding("tab", "look", "Look around", show=False, priority=True),
        Binding("x", "remove", "Remove from this view", show=False, priority=True),
    ]

    def __init__(self, *, id: str) -> None:
        super().__init__(id=id)
        self.embedded: abc.Mapping[str, Embedded | Gone] = {}  # by row key

    def named(self, key: RowKey | None) -> Embedded | Gone | None:
        return self.embedded.get(str(key.value)) if key else None

    def chosen(self) -> Embedded | Gone | None:
        return self.embedded.get(row_keys.at_cursor(self) or "")

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action in _EMBEDDED_ONLY:
            return self.chosen() is not None

        return super().check_action(action, parameters)

    def action_look(self) -> None:
        if chosen := self.chosen():
            self.post_message(ElsewhereTable.Look(chosen))

    def action_remove(self) -> None:
        if chosen := self.chosen():
            self.post_message(ElsewhereTable.Remove(chosen))
