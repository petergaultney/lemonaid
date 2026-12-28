"""Moving the cursor across the inbox's stacked tables as though they were one list.

The other-terminals table sits under the main one, and while searching, the matches on other
groves and then the archive's sit under both.
"""

from collections import abc

from textual.widgets import DataTable


def _shown(table: DataTable) -> bool:
    return bool(table.display and table.row_count)


def _next(
    table: DataTable, stacked: abc.Sequence[DataTable], below: bool
) -> tuple[DataTable, int] | None:
    """The nearest table above or below *table* with rows to move to, and its nearest row."""
    if table not in stacked:
        return None

    at = stacked.index(table)
    if below:
        return next(((t, 0) for t in stacked[at + 1 :] if _shown(t)), None)

    return next(
        (
            (t, max(0, t.row_count - 1))
            for t in reversed(stacked[:at])
            if _shown(t) or t is stacked[0]
        ),
        None,
    )


def up(table: DataTable, stacked: abc.Sequence[DataTable]) -> None:
    """From the top of a lower table, up to the bottom of the one above it."""
    found = _next(table, stacked, below=False) if table.cursor_coordinate.row == 0 else None
    if found is None:
        table.action_cursor_up()
        return

    found[0].focus()
    if found[0].row_count:
        found[0].move_cursor(row=found[1])


def down(table: DataTable, stacked: abc.Sequence[DataTable]) -> None:
    """From the bottom of a table, down to the top of the one below it."""
    at_bottom = table.cursor_coordinate.row >= table.row_count - 1
    found = _next(table, stacked, below=True) if at_bottom else None
    if found is None:
        table.action_cursor_down()
        return

    found[0].focus()
    found[0].move_cursor(row=found[1])


def to_end(table: DataTable, main: DataTable, last: bool) -> None:
    """To the first or last row of the focused table; from the other-terminals
    table, which nothing can be switched to, to the main table's.
    """
    if table.id == "other_sources_table":
        table = main
        table.focus()
    if table.row_count > 0:
        table.move_cursor(row=table.row_count - 1 if last else 0)


def first_shown(stacked: abc.Sequence[DataTable]) -> DataTable:
    """The first table with matches in it, else the first."""
    return next((t for t in stacked if _shown(t)), stacked[0])


def into_results(stacked: abc.Sequence[DataTable]) -> None:
    """From the search box down to the first table with matches in it."""
    first_shown(stacked).focus()
