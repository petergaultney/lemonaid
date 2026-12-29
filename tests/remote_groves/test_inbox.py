"""Searching the inbox for a lemon on a connected grove, and looking around it."""

import asyncio
import json

import pytest
from textual.widgets import DataTable, Static

from lemonaid.grove.window import data, links
from lemonaid.inbox import db
from lemonaid.inbox.tui.app import LemonaidApp
from lemonaid.inbox.tui.views.elsewhere_table import ElsewhereTable
from lemonaid.remote_groves import connections, look, snapshots
from tests.remote_groves import shared


@pytest.fixture
def pages(monkeypatch) -> list[str]:
    found: list[str] = []
    monkeypatch.setattr(links, "open_link", found.append)
    return found


@pytest.fixture(autouse=True)
def connected(monkeypatch):
    monkeypatch.delenv("TMUX", raising=False)
    connection = connections.save("https://orchard:8770", "Orchard", "")
    snapshots.keep(connection, json.loads(json.dumps(data.shown(shared.grove(monkeypatch)))), 9e12)
    return connection


def _add(name: str, status: str = "read") -> db.Notification:
    with db.connect() as conn:
        return db.add(
            conn,
            f"claude:{name}",
            "a message",
            name,
            {"cwd": "/tmp"},
            upsert=False,
            switch_source="tmux",
            status=status,
        )


def _run(steps):
    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await steps(app, pilot)

    asyncio.run(run())


async def _press(pilot, *keys):
    for key in keys:
        await pilot.press(key)
        await pilot.pause()


def test_a_search_lists_other_groves_between_the_inbox_and_the_archive(pages):
    _add("sage here")
    _add("sage before", "archived")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage")
        table = app.query_one(ElsewhereTable)
        label = app.query_one("#elsewhere_label", Static)
        assert "OTHER GROVES · 1 MATCH" in str(label.content)
        assert "Orchard" in str(table.get_row_at(0)[0]) and "SageWise" in str(
            table.get_row_at(0)[0]
        )
        assert "1 on other groves" in str(app.query_one("#status", Static).content)

        order = []
        await _press(pilot, "enter")
        for _ in range(3):
            order.append(app.focused.id)
            await _press(pilot, "down")
        assert order == ["main_table", "elsewhere_table", "history_table"]
        await _press(pilot, "up")
        assert app.focused is table
        await _press(pilot, "enter")
        assert pages == ["https://orchard:8770/lemon?channel=codex%3Am2"]

    _run(steps)


def test_looking_around_returns_to_the_search_and_its_row(pages):
    async def steps(app, pilot):
        await _press(pilot, "slash", *"e", "enter")
        table = app.query_one(ElsewhereTable)
        await _press(pilot, "down")
        row = table.cursor_row
        assert table.has_focus and row == 1
        await _press(pilot, "tab")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "backspace", "escape", "escape")
        assert app.focused is table and table.cursor_row == row and app._search_mode

    _run(steps)


def test_keys_that_change_a_lemon_do_nothing_to_another_groves(pages):
    here = _add("sage here")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage", "enter", "down")
        table = app.query_one(ElsewhereTable)
        assert table.has_focus
        for key in (*"arszpgmuHeGbo+", "backspace"):
            await _press(pilot, key)
            assert app.focused is table and len(app.screen_stack) == 1, key
        assert app.query_one("#main_table", DataTable).row_count == 1

    _run(steps)
    with db.connect() as conn:
        assert db.get(conn, here.id).status == "read"


def test_the_rows_go_when_the_search_ends_or_the_grove_is_disconnected(connected, pages):
    async def steps(app, pilot):
        table = app.query_one(ElsewhereTable)
        assert not table.display
        await _press(pilot, "slash", *"sage")
        assert table.display
        connections.remove(connected)
        app._refresh_inbox()
        assert not table.display
        connections.save("https://orchard:8770", "Orchard", "")
        await _press(pilot, "escape")
        assert not table.display

    _run(steps)


def test_enter_acts_on_no_other_lemon_once_the_chosen_one_has_gone(connected, pages):
    _add("sage here")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage", "enter", "down")
        assert app.focused is app.query_one(ElsewhereTable)
        connections.remove(connected)
        app._refresh_inbox()
        await pilot.pause()
        assert app.focused.id == "history_filter"
        await _press(pilot, "enter")
        assert app.focused.id == "main_table" and app._search_mode

    _run(steps)
    assert pages == []


def test_tab_in_the_search_box_looks_at_a_match_that_only_another_grove_has(pages):
    _add("sage here")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"mint", "tab")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "escape")
        assert app.focused.id == "history_filter" and app._content.filter_text == "mint"

        await _press(pilot, *["backspace"] * 4, *"sage", "tab")
        assert app.focused.id == "main_table"

    _run(steps)
