"""Searching the terminal grove for a lemon on a connected one, and looking around it."""

import asyncio
import json

import pytest

from lemonaid.grove.layout import state
from lemonaid.grove.tui import elsewhere
from lemonaid.grove.tui.app import GroveApp
from lemonaid.grove.tui.screen import GroveScreen
from lemonaid.grove.window import control, data, links
from lemonaid.remote_groves import connections, look, snapshots, terminal
from tests.grove.shared import block, lemon, opened, tree
from tests.remote_groves import shared


@pytest.fixture
def pages(monkeypatch) -> list[str]:
    found: list[str] = []
    monkeypatch.setattr(links, "open_link", found.append)
    return found


@pytest.fixture
def local(monkeypatch):
    connection = connections.save("https://orchard:8770", "Orchard", "")
    snapshots.keep(connection, json.loads(json.dumps(data.shown(shared.grove(monkeypatch)))), 9e12)
    return shared.grove(
        monkeypatch, (block("oak", "1", tree("oak", lemon("claude:o1", "SageLocal"))),)
    )


def _run(local, steps):
    async def run():
        app = GroveApp(lambda: local, 60.0, None, others=terminal.elsewhere())
        async with app.run_test(size=(160, 48)) as pilot:
            await opened(app, pilot)
            result = await steps(app, pilot)
            return result, app

    return asyncio.run(run())


def _drawn(app) -> str:
    """The screen as text."""
    return "\n".join(
        "".join(segment.text for segment in strip)
        for strip in app.screen._compositor.render_strips()
    )


async def _press(pilot, *keys):
    for key in keys:
        await pilot.press(key)
        await pilot.pause()


def test_a_search_goes_on_from_this_groves_matches_to_the_others_and_enter_opens_the_page(
    local, pages
):
    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage")
        panel = app.screen.query_one(elsewhere.Panel)
        assert panel.display and "SageWise" in str(panel.render())
        assert app.screen._found.chosen is None
        await _press(pilot, "down")
        assert app.screen._found.chosen == 0
        await _press(pilot, "down")
        assert app.screen._found.chosen is None
        await _press(pilot, "up", "enter")

    _, app = _run(local, steps)
    assert pages == ["https://orchard:8770/lemon?channel=codex%3Am2"]
    assert not app.return_value


def test_looking_around_shows_the_block_then_the_grove_and_goes_back_to_the_same_search(
    local, pages
):
    async def steps(app, pilot):
        search = app.screen
        await _press(pilot, "slash", *"sage", "down")
        before = search._where
        await _press(pilot, "tab")
        assert isinstance(app.screen, look.LookScreen)
        drawn = _drawn(app)
        assert all(shown in drawn for shown in ("Orchard · 1 herbs", "MintLeaf", "SageWise"))
        await _press(pilot, "backspace")
        assert isinstance(app.screen, GroveScreen)
        assert (app.screen._where.block, app.screen._grove.blocks[1].name) == ("", "roots")
        await _press(pilot, "escape")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "escape")
        assert app.screen is search and search._where == before

        await _press(pilot, "tab", "up", "enter", "o")

    _, app = _run(local, steps)
    assert pages == ["https://orchard:8770/lemon?channel=claude%3Am1"]


def test_the_whole_block_is_chosen_from_and_scrolls_to_the_lemon_chosen(local, pages, monkeypatch):
    more = [tree(f"plot{i}", lemon(f"claude:p{i}", f"PlotLemon{i}")) for i in range(60)]
    _said(monkeypatch, lemon("codex:m2", "SageWise"), more=more, asked=9.01e12)

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sagewise", "tab")
        assert "PlotLemon1" in _drawn(app) and "PlotLemon59" not in _drawn(app)
        await _press(pilot, "up")
        await pilot.pause()
        assert "PlotLemon59" in _drawn(app)
        await _press(pilot, "enter", "enter")

    _run(local, steps)
    assert pages == ["https://orchard:8770/lemon?channel=claude%3Ap59"]


def test_another_grove_can_not_be_edited_or_rearranged_from_here(local, pages):
    saved = state.load()

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sagewise", "tab", "backspace", "1")
        shown = app.screen
        await _press(pilot, "tab")
        assert not shown._where.selecting
        await _press(pilot, "alt+r")
        assert app.screen is shown
        for x in range(10, 150, 20):
            await pilot.mouse_down(offset=(x, 20))
            await pilot.hover(offset=(x + 9, 24))
            await pilot.mouse_up(offset=(x + 9, 24))
        assert app.screen is shown and not shown._drag

    _run(local, steps)
    assert state.load() == saved


def test_select_mode_and_no_connection_search_this_grove_alone(local, pages):
    async def steps(app, pilot):
        await _press(pilot, "tab", "slash", *"sage")
        assert not app.screen.query_one(elsewhere.Panel).display
        connections.remove(connections.listed()[0])
        await _press(pilot, "escape", "escape", "slash", *"sage")
        assert not app.screen.query_one(elsewhere.Panel).display

    _run(local, steps)


def test_a_grove_that_is_offline_is_still_looked_around_and_says_so(local, pages):
    snapshots.lost(connections.listed()[0], "connection refused", 9e12)

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sagewise")
        assert "offline" in str(app.screen.query_one(elsewhere.Panel).render())
        await _press(pilot, "tab")
        assert "connection refused" in _drawn(app)
        await _press(pilot, "backspace")
        assert "Orchard (offline)" in _drawn(app)

    _run(local, steps)


def test_a_block_that_goes_while_it_is_shown_stays_as_it_was_and_says_so(local, pages, monkeypatch):
    async def steps(app, pilot):
        await _press(pilot, "slash", *"sagewise", "tab")
        other = shared.grove(
            monkeypatch, (block("roots", "2", tree("beet", lemon("c:b", "Beet"))),)
        )
        snapshots.keep(connections.listed()[0], json.loads(json.dumps(data.shown(other))), 9.01e12)
        app.screen._refresh_block()
        await pilot.pause()
        assert "MintLeaf" in _drawn(app) and "no longer on this grove" in _drawn(app)

    _run(local, steps)


def _said(monkeypatch, *lemons, asked: float, more=()) -> None:
    """Orchard as it is by *asked*: one tree with *lemons*, and *more* trees."""
    grove = shared.grove(monkeypatch, (block("herbs", "1", tree("mint", *lemons), *more),))
    snapshots.keep(connections.listed()[0], json.loads(json.dumps(data.shown(grove))), asked)


def test_a_chosen_lemon_stays_chosen_as_others_come_and_nothing_replaces_it_once_gone(
    local, pages, monkeypatch
):
    monkeypatch.setattr(snapshots.time, "time", lambda: 9.1e12)
    wise, first = lemon("codex:m2", "SageWise"), lemon("claude:a0", "SageAble")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage", "down")
        assert app.screen._found.chosen_id.endswith("codex:m2")
        _said(monkeypatch, first, wise, asked=9.01e12)
        app.screen._redraw()
        assert app.screen._found.chosen_id.endswith("codex:m2")

        _said(monkeypatch, first, asked=9.02e12)
        app.screen._redraw()
        await _press(pilot, "enter", "tab")
        assert pages == [] and isinstance(app.screen, GroveScreen)
        assert "that lemon has gone" in _drawn(app)

        await _press(pilot, "down")
        assert app.screen._search().at == 0
        await _press(pilot, "down", "enter")

    _run(local, steps)
    assert pages == ["https://orchard:8770/lemon?channel=claude%3Aa0"]


def test_one_redraw_searches_once_and_drawing_again_changes_no_choice(local, pages, monkeypatch):
    asked, find = [], terminal._find
    monkeypatch.setattr(terminal, "_find", lambda text: asked.append(text) or find(text))

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sage", "down")
        screen = app.screen
        asked.clear()
        screen._redraw()
        assert asked == ["sage"]
        found, held = screen._found, screen._chosen_there
        connections.remove(connections.listed()[0])
        screen._ends = {}
        screen._show()
        assert (screen._found, screen._chosen_there, asked) == (found, held, ["sage"])

    _run(local, steps)


def test_a_running_grove_window_is_given_the_page_to_open(local, pages, monkeypatch):
    sent = []
    monkeypatch.setattr(control, "send", sent.append)

    async def steps(app, pilot):
        await _press(pilot, "slash", *"sagewise", "enter")

    _run(local, steps)
    assert (sent, pages) == (["page https://orchard:8770/lemon?channel=codex%3Am2"], [])
