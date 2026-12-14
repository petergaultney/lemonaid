"""`+` in `lma` lists the groups the inbox draws; Tab lists the rest, and `lma` remembers it until it exits."""

import pytest
from textual.widgets import DataTable, OptionList

from lemonaid import groups
from lemonaid.inbox import db

from .shared import channels, keep_sessions, run, session  # noqa: F401


@pytest.fixture
def inbox() -> None:
    """`archived`'s only lemon is archived; `current`'s is current; `stray`'s has no brief."""
    with db.connect() as conn:
        session(conn, "me", "working")
        old = session(conn, "old", "done")
        conn.execute("UPDATE notifications SET status = 'archived' WHERE channel = 'claude:old'")
        worker = session(conn, "worker", "working")
        db.add(conn, "claude:stray", "Started", "stray", {"tty": "/dev/ttys199", "cwd": "/tmp"})
        conn.execute(
            "UPDATE notifications SET switch_source = 'tmux' WHERE channel = 'claude:stray'"
        )
        conn.commit()
        for name, member in (("archived", old), ("current", worker), ("stray", "claude:stray")):
            groups.store.add(conn, groups.store.create(conn, name), [member])


def _listed(app) -> list[str]:
    options = app.screen.query_one("#group-options", OptionList)
    return [str(options.get_option_at_index(i).prompt) for i in range(options.option_count)]


def _header_keys(app) -> list[str]:
    table = app.query_one("#main_table", DataTable)
    return [str(key.value) for key in table.rows if str(key.value).startswith("group:")]


@pytest.mark.usefixtures("inbox")
def test_plus_lists_drawn_groups_and_remembers_tab_across_openings():
    async def steps(app, pilot):
        await pilot.pause()
        app.query_one("#main_table", DataTable).move_cursor(row=channels(app).index("claude:me"))
        await pilot.press("plus")
        await pilot.pause()
        first = _listed(app)
        await pilot.press("tab", "escape")
        await pilot.pause()
        await pilot.press("plus")
        await pilot.pause()
        again = _listed(app)
        await pilot.press("down", "down", "enter")
        await pilot.pause()
        return first, again, _header_keys(app)

    first, again, headers = run(steps)

    assert first == ["current", "stray"]
    assert again == ["current", "stray", "── inactive ──", "archived (inactive)"]
    with db.connect() as conn:
        archived = groups.store.find(conn, "archived")
    assert len(archived.members) == 2
    assert f"group:{archived.group_id}" in headers
