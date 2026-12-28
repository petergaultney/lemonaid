"""An embedded lemon in the terminal grove: opened, looked around and removed, but never edited."""

import asyncio
import dataclasses
import functools
import json

import pytest

from lemonaid.config import load_config
from lemonaid.grove.source import edits, live
from lemonaid.grove.tui.app import GroveApp
from lemonaid.grove.window import data, links
from lemonaid.grove.window import edits as window_edits
from lemonaid.inbox import db
from lemonaid.remote_groves import connections, look, selections, snapshots, terminal
from lemonaid.remote_groves.selections import Selection
from tests.grove.shared import opened
from tests.remote_groves import shared


@pytest.fixture
def pages(monkeypatch) -> list[str]:
    found: list[str] = []
    monkeypatch.setattr(links, "open_link", found.append)
    connection = connections.save("https://orchard:8770", "Orchard", "")
    given = json.loads(json.dumps(data.shown(shared.grove(monkeypatch))))
    given["blocks"][0]["uid"] = "uid-herbs"
    snapshots.keep(connection, given, 9e12)
    with db.connect() as conn:
        selections.add(conn, [Selection(connection.id, "block", "uid-herbs", "herbs", "")])
    return found


def _run(steps):
    config = load_config()

    async def run():
        app = GroveApp(
            functools.partial(live.fresh, config, None),
            60.0,
            functools.partial(edits.ask, config=config),
            others=terminal.elsewhere(),
        )
        async with app.run_test(size=(160, 48)) as pilot:
            await opened(app, pilot)
            await steps(app, pilot)

    asyncio.run(run())


async def _press(pilot, *typed):
    for key in typed:
        await pilot.press(key)
        await pilot.pause()


def _letter() -> tuple[str, str, str]:
    grove = live.fresh(load_config(), None)
    (shown,) = grove.blocks
    (tree,) = shown.trees
    return shown.digit, grove.arrangement.trees[(shown.name, tree.key)].letter, tree.key


def test_its_key_opens_its_page(pages):
    digit, letter, _ = _letter()
    _run(lambda _app, pilot: _press(pilot, digit, letter))
    assert pages == ["https://orchard:8770/lemon?channel=claude%3Am1"]


def test_edits_are_refused_and_l_looks_around_and_x_removes(pages):
    digit, letter, _ = _letter()

    async def steps(app, pilot):
        await _press(pilot, "tab", digit, letter)
        for key in "rsapgt":
            await _press(pilot, key)
            assert "Orchard, so it is changed there" in app.screen._where.note
            assert len(app.screen_stack) == 2
        await _press(pilot, "l")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "escape", "x")
        await app.workers.wait_for_complete()
        await pilot.pause()

    _run(steps)
    with db.connect() as conn:
        assert selections.listed(conn) == []


def test_the_window_refuses_the_same_edits_and_removes(pages):
    digit, _, key = _letter()
    grove, config = live.fresh(load_config(), None), load_config()
    make = functools.partial(window_edits.make, grove, config, digit=digit, key=key, channel="")

    for action in ("rename", "snooze", "archive", "pin", "group", "graft", "end", "end_tree"):
        said = make(action, answer="1h", rename_session=None)
        assert "Orchard, so it is changed there" in said, action
    assert dataclasses.asdict(grove) == dataclasses.asdict(live.fresh(config, None))
    assert make(
        "remove", answer=grove.blocks[0].trees[0].lemons[0].shown_by, rename_session=None
    ) == ("removed the block herbs from this view")
