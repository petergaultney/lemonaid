"""Keeping and following a connected grove's lemons from the terminal grove and inbox."""

import asyncio
import dataclasses
import json
import sqlite3
import threading

import pytest

from lemonaid import groups
from lemonaid.config import load_config
from lemonaid.grove.draw import canvas as canvases
from lemonaid.grove.draw import trees
from lemonaid.grove.layout import state
from lemonaid.grove.source import inbox_keys, live
from lemonaid.grove.tui import frame, keys
from lemonaid.grove.tui.screen import GroveScreen
from lemonaid.grove.window import data, links
from lemonaid.inbox import db
from lemonaid.inbox.tui.app import LemonaidApp
from lemonaid.inbox.tui.edits.group_picker import GroupPickerScreen
from lemonaid.inbox.tui.views.elsewhere_table import ElsewhereTable
from lemonaid.remote_groves import (
    cli,
    connections,
    find,
    keep_dialog,
    kept,
    look,
    opening,
    page,
    selections,
    snapshots,
)
from lemonaid.remote_groves.selections import Selection
from lemonaid.stand import browser_calls
from tests.grove.shared import block, lemon, tree
from tests.remote_groves import shared


def _known(made, name: str, **changes):
    return dataclasses.replace(made, lemon_id=f"{name}.work", brief_id=name, **changes)


MINT = _known(lemon("claude:m1", status="blocked"), "MintLeaf", unread=True)
SAGE = _known(lemon("codex:m2"), "SageWise")
BEET = _known(lemon("claude:b1"), "BeetRoot")


def _garden(*mint, beet=(BEET,)):
    return tuple(
        dataclasses.replace(
            block(name, digit, dataclasses.replace(tree(at, *lemons), uid=f"uid-{at}")),
            uid=f"uid-{name}",
        )
        for name, digit, at, lemons in (
            ("herbs", "1", "mint", mint or (MINT, SAGE)),
            ("roots", "2", "beet", beet),
        )
    )


@pytest.fixture
def pages(monkeypatch) -> list[str]:
    found: list[str] = []
    monkeypatch.setattr(links, "open_link", found.append)
    return found


@pytest.fixture(autouse=True)
def says(monkeypatch):
    """Orchard says it is made of these blocks, each time later than the last."""
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setattr(snapshots, "STALE_SECONDS", 1e15)
    connection = connections.save("https://orchard:8770", "Orchard", "")
    asked = iter(range(1, 1000))

    def say(*blocks) -> None:
        given = json.loads(json.dumps(data.shown(shared.grove(monkeypatch, blocks))))
        snapshots.keep(connection, given, float(next(asked)))

    say(*_garden())
    return say


def _choose(*chosen: Selection) -> None:
    with db.connect() as conn:
        selections.add(conn, [dataclasses.replace(s, grove=_orchard()) for s in chosen])


def _orchard() -> str:
    return connections.listed()[0].id


def _group(name: str, *members: str) -> str:
    with db.connect() as conn:
        group = groups.store.create(conn, name)
        groups.store.add(conn, group, members)
        return group.uid


def _add(name: str) -> None:
    with db.connect() as conn:
        db.add(
            conn, f"claude:{name}", "a message", name, {"cwd": "/tmp"}, upsert=False,
            switch_source="tmux", status="read",
        )  # fmt: skip


def _here() -> frame.Grove:
    return live.fresh(load_config(), None)


def _lemons(grove: frame.Grove) -> dict[str, str]:
    """Each lemon's Brief-ID, and the block it stands in."""
    found = [
        (m.brief_id or m.name, b.name) for b in grove.blocks for t in b.trees for m in t.lemons
    ]
    assert len(found) == len(dict(found))
    return dict(found)


def _follow(kind, target, label, group=""):
    return Selection("", kind, target, label, group)


async def _press(pilot, *typed):
    for key in typed:
        await pilot.press(key)
        await pilot.pause()


def _in_inbox(steps):
    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(140, 40)) as pilot:
            await pilot.pause()
            await steps(app, pilot)

    asyncio.run(run())


def test_a_lemon_and_a_tree_are_chosen_as_in_select_mode_and_the_search_is_left_as_it_was():
    async def steps(app, pilot):
        async def in_group(*typed):
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, GroupPickerScreen)
            await _press(pilot, *typed, "enter")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, look.LookScreen)

        await _press(pilot, "slash", *"mint", "enter", "tab")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "full_stop", "m", "1", "p")
        await in_group(*"herbal")
        await _press(pilot, "2", "dollar_sign", "b", "f")
        await in_group(*"cellar")
        await _press(pilot, "escape")
        assert app._search_mode and app.focused is app.query_one(ElsewhereTable)

    _in_inbox(steps)
    assert _lemons(_here()) == {"SageWise": "herbal", "BeetRoot": "cellar"}


def test_a_key_that_chooses_nothing_says_why_and_backspace_steps_out_to_the_whole_grove():
    async def steps(app, pilot):
        await _press(pilot, "slash", *"mint", "enter", "tab")
        shown = app.screen
        for typed, why in (("z", "no tree z"), ("7", "no block 7"), (".b", "no tree b")):
            await _press(pilot, *(("full_stop", typed[1]) if len(typed) > 1 else typed))
            assert app.screen is shown and why in shown._said
        await _press(pilot, "full_stop", "backspace")
        assert app.screen is shown
        await _press(pilot, "number_sign")
        assert isinstance(app.screen, keep_dialog.MenuScreen)
        await _press(pilot, "escape", "backspace")
        assert isinstance(app.screen, GroveScreen)
        await _press(pilot, "escape")
        assert app.screen is shown

    _in_inbox(steps)


def test_a_lemon_or_a_tree_is_chosen_only_when_its_grove_gives_it_a_lasting_id(says):
    says(*_garden(dataclasses.replace(MINT, lemon_id=""), SAGE))
    (orchard,) = snapshots.read()
    mint, sage = (find.on_channel(orchard, c) for c in ("claude:m1", "codex:m2"))

    kinds = ("lemon", "tree", "block")
    assert [bool(kept.problem(mint, kind)) for kind in kinds] == [True, False, False]
    assert "no brief" in kept.choose(mint, "lemon", "").said
    assert _lemons(_here()) == {}
    assert kept.choose(mint, "tree", "") == ("following mint in no group", True)
    assert set(_lemons(_here()).values()) == {""}


def test_a_followed_tree_and_block_gain_and_lose_members_and_a_kept_lemon_stays(says):
    _choose(
        _follow("tree", "uid-mint", "mint", _group("trees")),
        _follow("block", "uid-roots", "roots", _group("blocks")),
    )
    new = _known(lemon("claude:n1"), "NewLeaf")

    says(*_garden(MINT, SAGE, new))
    assert _lemons(_here())["NewLeaf"] == "trees"
    says(*_garden(MINT, SAGE, beet=(BEET, new)))
    assert _lemons(_here())["NewLeaf"] == "blocks"
    outside = block("shed", "3", tree("shelf", new))
    says(*_garden(), outside)
    assert "NewLeaf" not in _lemons(_here())

    _choose(_follow("lemon", "NewLeaf.work", "NewLeaf", _group("kept")))
    assert _lemons(_here())["NewLeaf"] == "kept"


def test_its_tree_is_labelled_with_its_grove_even_when_its_main_lemon_was_given_a_name(says):
    says(*_garden(dataclasses.replace(MINT, named=True)))
    _choose(_follow("tree", "uid-mint", "mint"))
    assert [spot.label for spot in _here().arrangement.trees.values()] == [f"{MINT.name} · Orchard"]


def test_its_grove_is_named_in_that_groves_color_on_the_terminal_grove():
    _choose(_follow("tree", "uid-mint", "mint"))
    here, color = _here(), snapshots.read()[0].color
    ((shown,),) = [block.trees for block in here.blocks]
    assert (shown.grove, shown.grove_color) == ("Orchard", color)

    canvas = canvases.blank(40, 1)
    shown = dataclasses.replace(shown, label="a long session name · Orchard")
    line = trees.short_tag(shown, "a", 24)
    assert line.rstrip().endswith("… · Orchard")
    trees.draw_tag(canvas, shown, (line,), 0, 0, (0, 0), 0.0)
    assert "".join(cell.char for cell in canvas.rows[0] if cell.bg == color) == " Orchard "


def test_a_remote_change_leaves_the_local_key_and_the_page_it_opens_alone(says):
    _add("local")
    _choose(_follow("lemon", "SageWise.work", "SageWise", _group("herbal")))
    before = _here()
    channel = opening.channel(_orchard(), "codex:m2")
    key = keys.names(before.blocks, before.arrangement)[channel]

    renamed = dataclasses.replace(SAGE, name="another name")
    says(
        block(
            "moved", "4", dataclasses.replace(tree("elsewhere", BEET, renamed), uid="uid-elsewhere")
        )
    )
    after = _here()

    assert keys.names(after.blocks, after.arrangement)[channel] == key
    assert opening.page(channel) == ("https://orchard:8770/lemon?channel=codex%3Am2", "")


def test_offline_lemons_keep_their_place_uncounted_and_count_again_once_back(monkeypatch):
    _choose(_follow("tree", "uid-mint", "mint"))
    online = _here()
    assert "1 unread" in frame.summary(online)
    assert sorted(inbox_keys.statuses_elsewhere(online)) == ["blocked", "idle"]

    snapshots.lost(connections.listed()[0], "refused", 5000.0)
    offline = _here()
    assert _lemons(offline) == _lemons(online)
    assert offline.arrangement.trees == online.arrangement.trees
    assert frame.summary(offline).startswith("0 lemons") and "unread" not in frame.summary(offline)
    assert inbox_keys.statuses_elsewhere(offline) == []


def test_a_follow_whose_tree_is_gone_says_so_until_it_is_removed(says, pages):
    _choose(_follow("tree", "uid-mint", "mint"))
    later = dataclasses.replace(tree("mint", BEET), uid="uid-later")
    says(block("herbs", "1", later))

    assert _lemons(_here()) == {"the tree mint is gone": ""}
    (gone,) = kept.shown()
    assert opening.page(gone.channel) == ("", "Orchard no longer has it")
    assert kept.remove({gone.by.id}, {gone.channel}) == "removed the tree mint from this view"
    assert _here().blocks == ()


def test_removing_a_lemon_that_a_follow_still_includes_says_what_shows_it():
    _choose(_follow("lemon", "SageWise.work", "SageWise"), _follow("tree", "uid-mint", "mint"))
    channel = opening.channel(_orchard(), "codex:m2")

    lemon, tree = (f"{_orchard()}:{kind}" for kind in ("lemon:SageWise.work", "tree:uid-mint"))
    assert "still shown by following the tree mint" in kept.remove({lemon}, {channel})
    assert kept.remove({tree}, {channel}) == "removed the tree mint from this view"
    assert kept.remove({tree}, {channel}) == "that is no longer shown here"


def test_a_deleted_local_group_leaves_its_lemons_in_no_group_and_an_emptied_one_keeps_them():
    _choose(_follow("tree", "uid-mint", "mint", _group("herbal")))
    _group("herbal")  # made again, while it has no lemon of its own
    assert set(_lemons(_here()).values()) == {"herbal"}

    with db.connect() as conn:
        groups.store.delete(conn, groups.store.find(conn, "herbal"))
    assert set(_lemons(_here()).values()) == {""}


def test_the_inbox_lists_them_by_local_key_opens_their_pages_and_removes_them(pages):
    _add("local")
    _choose(_follow("tree", "uid-mint", "mint"))

    async def steps(app, pilot):
        table = app.query_one(ElsewhereTable)
        assert table.display and table.row_count == 2
        found = app._content.inbox.grove
        key = keys.names(found.blocks, found.arrangement)[table.chosen().id]
        assert key in str(table.get_row_at(0)[0])
        await _press(pilot, "down", "enter")
        assert app.focused is table
        assert pages == ["https://orchard:8770/lemon?channel=claude%3Am1"]
        await _press(pilot, *"arsmuGe")
        assert len(app.screen_stack) == 1 and table.row_count == 2
        await _press(pilot, *key)
        assert len(pages) == 2
        await _press(pilot, "x")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert not table.display

    _in_inbox(steps)


def _drawn(app) -> list[str]:
    main = app._content.inbox.main
    return [" ".join(str(c) for c in main.get_row_at(row)) for row in range(main.row_count)]


def test_the_inbox_puts_them_under_their_group_where_it_folds_and_local_edits_do_nothing(pages):
    _add("local")
    _choose(_follow("tree", "uid-mint", "mint", _group("herbal", "claude:local")))

    async def steps(app, pilot):
        main = app._content.inbox.main
        header, local, mint, sage = _drawn(app)
        (drawn,) = app._content.inbox.headers.values()
        assert "herbal" in header and "local" in local
        assert (drawn.visible, drawn.elsewhere, dict(drawn.status_counts)) == (3, 2, {"blocked": 1})
        assert "MintLeaf" in mint and "SageWise" in sage
        assert "Orchard" in mint and "Orchard" in sage
        assert not app.query_one(ElsewhereTable).display

        main.move_cursor(row=2)
        await _press(pilot, *"arsmuGeH", "enter")
        assert len(app.screen_stack) == 1 and main.row_count == 4
        assert pages == ["https://orchard:8770/lemon?channel=claude%3Am1"]
        await _press(pilot, "tab")
        assert isinstance(app.screen, look.LookScreen)
        await _press(pilot, "escape")

        main.move_cursor(row=1)
        await _press(pilot, "tab")
        (header, kept_row) = _drawn(app)
        assert "▸" in header and "local" in kept_row
        main.move_cursor(row=0)
        await _press(pilot, "enter")
        assert len(_drawn(app)) == 4

        main.move_cursor(row=3)
        await _press(pilot, "x")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert len(_drawn(app)) == 2

    _in_inbox(steps)


def test_a_group_with_only_other_groves_lemons_has_a_header_and_offline_ones_leave_its_badges():
    _choose(_follow("tree", "uid-mint", "mint", _group("herbal")))

    async def steps(app, pilot):
        inbox = app._content.inbox
        assert len(_drawn(app)) == 3
        (header,) = inbox.headers.values()
        assert dict(header.status_counts) == {"blocked": 1}

        snapshots.lost(connections.listed()[0], "refused", 5000.0)
        app._refresh_inbox()
        await app.workers.wait_for_complete()
        await pilot.pause()
        (header,) = inbox.headers.values()
        assert header.status_counts == () and header.elsewhere == 2
        assert all("offline" in row for row in _drawn(app)[1:])

    _in_inbox(steps)


def test_a_local_search_finds_an_embedded_lemon_once():
    _choose(_follow("tree", "uid-mint", "mint"))
    assert keys.matches(_here().blocks, "sage") == []


def _seen(chosen="claude:m1", block="uid-herbs") -> page.Seen:
    ids = {"claude:m1": "MintLeaf.work", "codex:m2": "SageWise.work"}
    return {"chosen": [chosen, ids.get(chosen, "")], "tree": "uid-mint", "block": block}


def test_the_page_is_given_the_groups_and_keeps_the_answer():
    _group("herbal", "claude:left")
    offered = page.offers(_orchard(), _seen(), "lemon")
    assert offered == {"problem": "", "groups": ["herbal"]}
    assert page.keep(_orchard(), _seen(), "lemon", "herbal") == {
        "said": 'showing MintLeaf in "herbal"',
        "done": True,
    }
    assert _lemons(_here()) == {"MintLeaf": "herbal"}
    assert page.offers(_orchard(), _seen("claude:left"), "lemon")["problem"]
    assert "can't follow" in page.offers(_orchard(), _seen(), "grove")["problem"]
    assert "can't follow" in page.keep(_orchard(), _seen(), "grove", "")["said"]


def test_a_phones_list_finds_a_lemon_to_pull_in_and_then_shows_it_as_its_own():
    _group("herbal", "claude:left")
    api = object.__new__(browser_calls.WebApi)
    assert api.remote_listed("") == [] and "remote_listed" in browser_calls.CALLS
    [found] = api.remote_listed("mintleaf")
    lemon = found["lemon"]
    assert (lemon["brief_id"], lemon["grove"], lemon["status"]) == (
        "MintLeaf",
        "Orchard",
        "blocked",
    )
    assert lemon["channel"] == opening.channel(_orchard(), "claude:m1")

    assert page.keep(found["grove"], found["seen"], "lemon", "herbal")["done"]
    drawn = [
        each
        for block in data.shown(_here())["blocks"]
        for tree in block["trees"]
        for each in tree["lemons"]
    ]
    assert {**drawn[0], "shown_by": ""} == {**lemon, "shown_by": ""}


def test_a_phones_list_leaves_out_what_a_grove_shows_from_a_third(says):
    says(*_garden(MINT, dataclasses.replace(SAGE, channel="far:maple:codex:m2")))
    assert [m["lemon"]["brief_id"] for m in page.listed("e")] == ["MintLeaf", "BeetRoot"]


def test_the_page_keeps_nothing_when_what_it_showed_has_changed(says):
    says(*_garden(SAGE, beet=(BEET, MINT)))  # MintLeaf moved to the other tree and block
    for kind in ("tree", "block", "lemon"):
        assert page.keep(_orchard(), _seen(), kind, "herbal") == {
            "said": kept.CHANGED,
            "done": False,
        }
    says(*_garden(MINT, dataclasses.replace(SAGE, lemon_id="Other.work")))
    assert "has changed" in page.keep(_orchard(), _seen("codex:m2"), "lemon", "herbal")["said"]
    assert _lemons(_here()) == {}
    with db.connect() as conn:
        assert groups.store.all_groups(conn) == []


def test_a_marked_lemon_that_has_left_is_offered_nothing(says):
    async def steps(app, pilot):
        await _press(pilot, "slash", *"mint", "enter", "tab")
        says(*_garden(SAGE))
        app.screen._refresh_block()
        for key in ("enter", "number_sign", "m"):
            app.screen._said = ""
            await _press(pilot, key)
            assert isinstance(app.screen, look.LookScreen), key
            assert "has changed" in app.screen._said, key

    _in_inbox(steps)


def test_a_lemon_that_leaves_while_its_group_is_asked_for_is_not_kept_and_makes_no_group(says):
    async def steps(app, pilot):
        await _press(pilot, "slash", *"mint", "enter", "tab", "enter", "p")
        await app.workers.wait_for_complete()
        await pilot.pause()
        says(*_garden(SAGE))
        await _press(pilot, *"herbal", "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert "has changed" in app.screen._said

    _in_inbox(steps)
    with db.connect() as conn:
        assert selections.listed(conn) == [] and groups.store.all_groups(conn) == []


def test_a_lemon_of_a_grove_that_stopped_answering_can_still_be_kept():
    snapshots.lost(connections.listed()[0], "refused", 5000.0)
    assert "showing MintLeaf" in page.keep(_orchard(), _seen(), "lemon", "")["said"]


def test_removing_ends_the_choice_that_was_drawn_though_the_lemon_has_moved(says, pages):
    _choose(_follow("block", "uid-herbs", "herbs"), _follow("block", "uid-roots", "roots"))

    async def steps(app, pilot):
        table = app.query_one(ElsewhereTable)
        table.focus()
        assert table.chosen().by.target == "uid-herbs"
        says(*_garden(SAGE, beet=(BEET, MINT)))
        await _press(pilot, "x")
        await app.workers.wait_for_complete()

    drawn = _here()
    herbs = next(m.shown_by for b in drawn.blocks for t in b.trees for m in t.lemons)
    _in_inbox(steps)
    with db.connect() as conn:
        assert [s.target for s in selections.listed(conn)] == ["uid-roots"]
    assert herbs == f"{_orchard()}:block:uid-herbs"


def test_keeping_and_removing_leave_the_screens_thread_free(monkeypatch):
    _choose(_follow("tree", "uid-mint", "mint", _group("herbal")))
    threads: dict[str, threading.Thread] = {}

    def noted(name: str):
        real = getattr(kept, name)

        def call(*args):
            threads[name] = threading.current_thread()
            return real(*args)

        return call

    for name in ("group_names", "choose", "remove"):
        monkeypatch.setattr(kept, name, noted(name))

    async def steps(app, pilot):
        async def settle():
            await app.workers.wait_for_complete()
            await pilot.pause()

        app._content.inbox.main.move_cursor(row=1)
        await _press(pilot, "tab", "enter", "p")
        await settle()
        await _press(pilot, *"herbal", "enter")
        await settle()
        await _press(pilot, "escape", "x")
        await settle()

    _in_inbox(steps)
    assert set(threads) == {"group_names", "choose", "remove"}
    assert threading.main_thread() not in threads.values()


def test_a_change_the_database_refuses_says_so_and_leaves_the_app_running(monkeypatch):
    _choose(_follow("tree", "uid-mint", "mint", _group("herbal")))

    def locked(*_args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(kept, "remove", locked)

    async def steps(app, pilot):
        said: list[str] = []
        monkeypatch.setattr(app, "notify", lambda what, **_: said.append(what))
        app._content.inbox.main.move_cursor(row=1)
        await _press(pilot, "x")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert said == ["nothing changed: database is locked"] and len(_drawn(app)) == 3

    _in_inbox(steps)


def test_a_paired_browser_is_given_the_lemons_page(monkeypatch):
    _choose(_follow("tree", "uid-mint", "mint"))
    api = object.__new__(browser_calls.WebApi)
    url = "https://orchard:8770/lemon?channel=codex%3Am2"
    assert api.jump(opening.channel(_orchard(), "codex:m2")) == {"page": url}
    assert "no longer connected" in api.jump(opening.channel("other", "codex:m2"))


def test_disconnecting_removes_what_was_chosen_of_it(capsys):
    _choose(_follow("tree", "uid-mint", "mint"))
    cli._cmd_disconnect(type("Args", (), {"grove": "Orchard"}))
    with db.connect() as conn:
        assert selections.listed(conn) == []
    assert state.load() is not None


def test_the_picker_says_where_no_group_is_but_matches_only_group_names():
    picker = keep_dialog._PullPicker("Which?", [keep_dialog._NO_GROUP, "no group", "pack"])
    nowhere = (keep_dialog._NO_GROUP, "no group (the packhouse, or block 0)")
    assert picker._choices("no group") == [nowhere, ("no group", "no group")]
    assert picker._choices("pack") == [("pack", "pack")]


@pytest.mark.parametrize(
    "keys, said", [([], "in no group"), (["down"], 'in "no group"')], ids=["ungrouped", "a group"]
)
def test_a_group_called_no_group_and_no_group_are_chosen_apart(keys, said):
    _group("no group", "claude:local")

    async def steps(app, pilot):
        await _press(pilot, "slash", *"mint", "enter", "tab", "enter", "p")
        await app.workers.wait_for_complete()
        await pilot.pause()
        await _press(pilot, *keys, "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert said in app.screen._said

    _in_inbox(steps)
