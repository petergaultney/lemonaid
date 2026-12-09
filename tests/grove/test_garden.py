import asyncio
import dataclasses

import pytest

from lemonaid.grove.draw import canvas, scene_parts
from lemonaid.grove.layout import arrange, edit, state, terrain
from lemonaid.grove.model import Plot
from lemonaid.grove.tui import drop, garden, keys
from lemonaid.grove.tui.app import GroveApp
from lemonaid.grove.tui.frame import Grove, render

from .shared import NOW, block, opened, tree
from .test_frame import BLOCKS, GROVE

_SIZE = (160, 48)


def _screen_box(name: str) -> tuple[int, int, int, int]:
    plot = GROVE.arrangement.plots[name]
    view = scene_parts.grove_view(_SIZE, GROVE.arrangement)
    x0, y0 = view.screen(plot.x, plot.y)
    x1, y1 = view.screen(plot.x + plot.w, plot.y + plot.h)
    return round(x0), round(y0), round(x1), round(y1)


def _grab(name: str, at: tuple[int, int]) -> garden.Drag:
    digit = next(b.digit for b in GROVE.blocks if b.name == name)
    drag = garden.grab(GROVE, keys.Where(), _SIZE, at, (digit,))
    assert drag is not None
    return drag


def test_the_middle_of_a_block_moves_it_and_its_edge_resizes_it():
    x0, y0, x1, y1 = _screen_box("shop")
    middle = _grab("shop", ((x0 + x1) // 2, (y0 + y1) // 2))
    edge = _grab("shop", (x1 - 1, (y0 + y1) // 2))
    assert middle.sides == frozenset() and edge.sides == {"right"}

    plot = GROVE.arrangement.plots["shop"]
    wider = drop.dragged(GROVE, dataclasses.replace(edge, moved=(4, 0))).arrangement
    assert wider.plots["shop"] == dataclasses.replace(plot, w=plot.w + 4)


def test_a_block_dropped_on_another_is_refused():
    shop, relay = GROVE.arrangement.plots["shop"], GROVE.arrangement.plots["relay"]
    drag = dataclasses.replace(
        _grab("shop", (0, 0)), sides=frozenset(), moved=(relay.x - shop.x, relay.y - shop.y)
    )
    assert drop.refused(GROVE, drag) == "another block's ground is there"


def test_a_tree_moves_inside_its_block_but_not_out_of_it_or_onto_another():
    block = GROVE.blocks[0]
    tree = block.trees[1]
    letter = GROVE.arrangement.trees[(block.name, tree.key)].letter
    view = scene_parts.block_view(canvas.blank(*_SIZE), GROVE.arrangement, block)
    drag = garden.grab(GROVE, keys.Where(block="1"), _SIZE, (10, 10), ("1", letter))
    assert drag and drag.tree == tree.key and drag.scale == (view.sx, view.sy)

    at = GROVE.arrangement.trees[(block.name, tree.key)]
    lead = GROVE.arrangement.trees[(block.name, block.trees[0].key)]
    onto = dataclasses.replace(drag, moved=(lead.cx - at.cx, lead.cy - at.cy))
    assert drop.refused(GROVE, onto) == "tree l stands there"
    away = dataclasses.replace(drag, moved=(1000, 0))
    assert drop.refused(GROVE, away) == "its trunk would be off the block"


def test_dragging_a_block_saves_where_it_was_dropped():
    x0, y0, x1, y1 = _screen_box("relay")
    start = ((x0 + x1) // 2, (y0 + y1) // 2)
    before = GROVE.arrangement.plots["relay"]
    state.save({"version": 1, "plots": {"relay": dataclasses.asdict(before)}, "trees": {}})

    async def run() -> None:
        app = GroveApp(lambda: GROVE, 60.0, None)
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            await pilot.mouse_down(offset=start)
            await pilot.hover(offset=(start[0], start[1] + 3))
            await pilot.mouse_up(offset=(start[0], start[1] + 3))
            await app.workers.wait_for_complete()
            await pilot.pause()

    asyncio.run(run())
    saved = state.load()["plots"]["relay"]
    assert (saved["x"], saved["y"]) != (before.x, before.y)
    assert saved["x"] == before.x and saved["y"] > before.y


def test_a_block_dragged_to_nothing_still_draws_and_is_refused():
    plot = GROVE.arrangement.plots["shop"]
    _x0, y0, x1, y1 = _screen_box("shop")
    drag = dataclasses.replace(_grab("shop", (x1 - 1, (y0 + y1) // 2)), moved=(-plot.w - 3, 0))
    render(drop.dragged(GROVE, drag), keys.Where(), *_SIZE, 0.0)
    assert drop.refused(GROVE, drag) == "a block needs at least 12 columns and 5 rows"


def test_a_dropped_tree_stays_where_it_was_dropped_or_is_refused():
    blocks = (block("sample", "1", *(tree(f"tree-{i}") for i in range(6))),)
    arrangement, saved = arrange.arrange(blocks, {"plots": {}, "trees": {}}, NOW)
    grove = Grove(blocks, arrangement, saved)
    at = arrangement.trees[("sample", "tree-1")]
    drag = garden.grab(grove, keys.Where(block="1"), _SIZE, (10, 10), ("1", at.letter))
    assert drag is not None
    kept = 0
    for moved in [
        (16 - at.cx, 8 - at.cy),
        *((dx, dy) for dx in range(-24, 25, 3) for dy in (-3, 0, 3)),
    ]:
        try:
            changed = drop.drop(grove, dataclasses.replace(drag, moved=moved), NOW)(saved)
        except edit.EditError:
            continue
        again = arrange.arrange(blocks, changed, NOW)[0].trees[("sample", "tree-1")]
        assert (again.cx, again.cy) == (at.cx + moved[0], at.cy + moved[1]), moved
        kept += 1
    assert kept


def test_a_drop_checks_the_saved_layout_not_the_one_it_was_dragged_on():
    arrangement, saved = arrange.arrange(BLOCKS, {"plots": {}, "trees": {}}, NOW)
    old = Grove(BLOCKS, arrangement, saved)
    drag = dataclasses.replace(_grab("relay", (0, 0)), sides=frozenset(), moved=(-60, 10))
    assert drop.refused(old, drag) == ""

    state.save(saved)
    relay = arrangement.plots["relay"]
    state.update(lambda s: edit.move(s, "shop", relay.x - 60, relay.y + 10))
    with pytest.raises(edit.EditError, match="another block's ground"):
        state.update(drop.drop(old, drag, NOW))
    assert state.load()["plots"]["relay"]["x"] == relay.x


def test_a_drop_is_refused_when_a_tree_arrived_in_its_block_during_the_drag():
    arrangement, saved = arrange.arrange(BLOCKS, {"plots": {}, "trees": {}}, NOW)
    old = Grove(BLOCKS, arrangement, saved)
    _x0, y0, x1, y1 = _screen_box("shop")
    drag = dataclasses.replace(_grab("shop", (x1 - 1, (y0 + y1) // 2)), moved=(-2, 0))
    assert drop.refused(old, drag) == ""

    newer = (dataclasses.replace(BLOCKS[0], trees=(*BLOCKS[0].trees, tree("new-one"))), *BLOCKS[1:])
    _, saved = arrange.arrange(newer, saved, NOW)
    width = saved["plots"]["shop"]["w"]
    with pytest.raises(edit.EditError, match="changed while you dragged"):
        drop.drop(old, drag, NOW)(saved)
    assert saved["plots"]["shop"]["w"] == width


def test_a_tree_dropped_by_its_blocks_edge_is_taken_though_its_tag_reaches_past():
    block = GROVE.blocks[0]
    tree_ = block.trees[1]
    at = GROVE.arrangement.trees[(block.name, tree_.key)]
    plot = GROVE.arrangement.plots[block.name]
    drag = garden.grab(GROVE, keys.Where(block="1"), _SIZE, (10, 10), ("1", at.letter))
    to_edge = dataclasses.replace(drag, moved=(plot.w - 4 - at.cx, plot.h // 2 - at.cy))
    assert drop.refused(GROVE, to_edge) == ""


def test_a_dropped_trees_lemon_list_is_placed_beside_it_again():
    block = GROVE.blocks[0]
    tree_ = block.trees[1]
    letter = GROVE.arrangement.trees[(block.name, tree_.key)].letter
    lists = {("1", *_SIZE): {tree_.key: (0, 0, 0.0), block.trees[0].key: (5, 5, 0.0)}}

    async def run() -> None:
        app = GroveApp(lambda: GROVE, 60.0, None)
        app._lists = lists
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            await pilot.press("1")
            await pilot.pause()
            app.screen._lists = lists
            app.screen._drag = garden.grab(
                GROVE, keys.Where(block="1"), _SIZE, (10, 10), ("1", letter)
            )
            app.screen._drag = dataclasses.replace(app.screen._drag, moved=(1, 0))
            app.screen.on_mouse_up(None)
            await app.workers.wait_for_complete()

    asyncio.run(run())
    assert lists[("1", *_SIZE)].get(tree_.key) != (0, 0, 0.0)


@pytest.mark.parametrize(
    ("mouse", "expected"),
    [
        ([], "1"),  # no mouse at all
        (["down"], "1"),  # a press whose release never came
        (["down", "up"], "1"),  # a click
    ],
)
def test_typing_reaches_the_grove_whatever_the_mouse_did_first(mouse, expected):
    x0, y0, x1, y1 = _screen_box("relay")
    at = ((x0 + x1) // 2, (y0 + y1) // 2)

    async def run() -> str:
        app = GroveApp(lambda: GROVE, 60.0, None)
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            for event in mouse:
                await (pilot.mouse_down if event == "down" else pilot.mouse_up)(offset=at)
            await pilot.press("1")
            await pilot.pause()
            return app.screen._where.block

    assert asyncio.run(run()) == expected


@pytest.mark.parametrize(
    "before",
    [[], ["down"], ["down", "up"], ["question_mark", "x"]],
    ids=["nothing", "a press never released", "a click", "the key panel"],
)
def test_every_lemons_key_typed_into_the_grove_chooses_it(before):
    names = keys.names(GROVE.blocks, GROVE.arrangement)
    x0, y0, x1, y1 = _screen_box("relay")
    on_a_block = ((x0 + x1) // 2, (y0 + y1) // 2)

    async def run(typed: str) -> list[str]:
        chosen: list[str] = []
        app = GroveApp(lambda: GROVE, 60.0, None, choose=lambda c: chosen.append(c) or "")
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            for step in before:
                if step == "down":
                    await pilot.mouse_down(offset=on_a_block)
                elif step == "up":
                    await pilot.mouse_up(offset=on_a_block)
                else:
                    await pilot.press(step)
            await pilot.press(*typed)
            await pilot.pause()
        return chosen

    for channel, typed in names.items():
        assert asyncio.run(run(typed)) == [channel], typed


def test_a_dragged_trees_lemon_list_moves_with_it_and_returns_if_put_back(monkeypatch):
    block = GROVE.blocks[0]
    tree_ = block.trees[1]
    letter = GROVE.arrangement.trees[(block.name, tree_.key)].letter
    lists = {("1", *_SIZE): {tree_.key: (0, 0, 0.0), block.trees[0].key: (5, 5, 0.0)}}
    drawn: list = []

    def render_(*args):
        drawn.append(args[5])  # the lemon lists
        return render(*args)

    monkeypatch.setattr("lemonaid.grove.tui.screen.render", render_)

    async def run() -> None:
        app = GroveApp(lambda: GROVE, 60.0, None)
        app._lists = lists
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            await pilot.press("1")
            await pilot.pause()
            app.screen._lists = lists
            drag = garden.grab(GROVE, keys.Where(block="1"), _SIZE, (10, 10), ("1", letter))
            app.screen._drag = dataclasses.replace(drag, moved=(3, 0))
            app.screen._redraw()
            await pilot.press("escape")
            await pilot.pause()

    asyncio.run(run())
    loose = [d for d in drawn if d is not lists]
    assert loose and all(d[("1", *_SIZE)].get(tree_.key) != (0, 0, 0.0) for d in loose)
    assert drawn[-1] is lists  # put back, the list is drawn where it is remembered


def test_a_tree_dragged_away_and_back_is_drawn_from_the_remembered_lists_on_release(monkeypatch):
    block = GROVE.blocks[0]
    tree_ = block.trees[1]
    letter = GROVE.arrangement.trees[(block.name, tree_.key)].letter
    lists = {("1", *_SIZE): {tree_.key: (2, 2, 0.0)}}
    drawn: list = []

    def render_(*args):
        drawn.append(args[5])  # the lemon lists
        return render(*args)

    monkeypatch.setattr("lemonaid.grove.tui.screen.render", render_)

    async def run() -> str:
        app = GroveApp(lambda: GROVE, 60.0, None)
        app._lists = lists
        async with app.run_test(size=_SIZE) as pilot:
            await opened(app, pilot)
            await pilot.press("1")
            await pilot.pause()
            app.screen._lists = lists
            drag = garden.grab(GROVE, keys.Where(block="1"), _SIZE, (10, 10), ("1", letter))
            app.screen._drag, app.screen._dragged = dataclasses.replace(drag, moved=(3, 0)), True
            app.screen._drag_frame()
            app.screen._drag = drag
            app.screen.on_mouse_up(None)
            return app.screen._where.note

    assert asyncio.run(run()) == ""
    # Each frame draws the grove twice, at rest and at the pulse's darkest.
    assert all(d is not lists for d in drawn[-4:-2]) and all(d is lists for d in drawn[-2:])


def test_every_resize_a_drag_accepts_is_dropped_at_that_size():
    blocks = (block("sample", "1", *(tree(f"tree-{i}") for i in range(6))),)
    grove = Grove(blocks, *arrange.arrange(blocks, {"plots": {}, "trees": {}}, NOW))
    plot = grove.arrangement.plots["sample"]
    cutting = 0  # accepted resizes whose edges cut a tree off, for it to be pushed back on
    for side in ("left", "right", "top", "bottom"):
        for d in range(-12, 13):
            moved = (d, 0) if side in ("left", "right") else (0, d)
            drag = garden.Drag(blocks[0], "", frozenset({side}), (0, 0), (1.0, 1.0), moved)
            if drop.refused(grove, drag):
                continue

            aim = drop.dragged(grove, drag).arrangement.plots["sample"]
            changed = drop.drop(grove, drag, NOW)(grove.saved)
            assert arrange.arrange(blocks, changed, NOW)[0].plots["sample"] == aim, (side, d)
            shifted = {
                key: {**spot, "x": spot["x"] + plot.x - aim.x, "y": spot["y"] + plot.y - aim.y}
                for key, spot in grove.saved["trees"]["sample"].items()
            }
            cutting += bool(arrange.cut_off({"w": aim.w, "h": aim.h}, shifted))
    assert cutting


def test_open_ground_is_grabbed_and_dragged_like_a_block():
    plot = dataclasses.replace(GROVE.arrangement.plots["shop"], x=150, y=44)
    grove = dataclasses.replace(
        GROVE, arrangement=dataclasses.replace(GROVE.arrangement, open=(plot,))
    )
    view = scene_parts.grove_view(_SIZE, grove.arrangement)
    x0, y0 = view.screen(plot.x, plot.y)
    x1, y1 = view.screen(plot.x + plot.w, plot.y + plot.h)
    middle = (round(x0 + x1) // 2, round(y0 + y1) // 2)

    drag = garden.grab(grove, keys.Where(), _SIZE, middle, ())
    assert drag is not None and drag.open == 0 and drag.sides == frozenset()

    moved = dataclasses.replace(drag, moved=(-3, 2))
    assert drop.refused(grove, moved) == ""
    assert drop.dragged(grove, moved).arrangement.open[0].x == 147
    relay = GROVE.arrangement.plots["relay"]
    onto_a_block = dataclasses.replace(drag, moved=(relay.x - plot.x, relay.y - plot.y))
    assert drop.refused(grove, onto_a_block)


def _saved_with_open(*plots: tuple[str, Plot]) -> dict:
    return {
        "plots": {
            **{
                name: {**dataclasses.asdict(plot), "open_since": None}
                for name, plot in GROVE.arrangement.plots.items()
            },
            **{name: {**dataclasses.asdict(plot), "open_since": 1.0} for name, plot in plots},
        },
        "trees": {},
        "roads": [],
        "stream": [],
    }


def test_a_dropped_open_ground_is_found_again_by_what_it_was_not_its_index():
    a = dataclasses.replace(GROVE.arrangement.plots["shop"], x=150, y=40, seed=1)
    b = dataclasses.replace(a, x=150, y=52, seed=2)
    grove = dataclasses.replace(
        GROVE, arrangement=dataclasses.replace(GROVE.arrangement, open=(a, b))
    )
    drag = dataclasses.replace(
        garden.Drag(garden._NO_BLOCK, "", frozenset(), (0, 0), (1.0, 1.0), open=0, open_was=a),
        moved=(0, 2),
    )
    both = _saved_with_open(("a", a), ("b", b))
    only_b = _saved_with_open(("b", b))

    moved = drop.drop(grove, drag)(both)
    assert moved["plots"]["a"]["y"] == 42 and moved["plots"]["b"]["y"] == 52
    for gone in (only_b, _saved_with_open()):
        with pytest.raises(edit.EditError):
            drop.drop(grove, drag)(gone)


def _grove_by_a_stream(x: int, y: int, w: int, h: int, seed: int = 3) -> Grove:
    blocks = (block("g", "1", tree("a")),)
    plot = {"x": x, "y": y, "w": w, "h": h, "roundness": 4.5, "seed": seed, "texture": "rows"}
    plot |= {"clear": list(terrain.GAP)}  # already placed, as the drag tests need it where it is
    saved = {"plots": {"g": plot}, "trees": {}, "roads": [], "stream": [[0, 30], [210, 30]]}
    arrangement, kept = arrange.arrange(blocks, saved, NOW)
    return Grove(blocks, arrangement, kept)


def _drag(grove: Grove, sides: frozenset, moved, scale=(1.5, 1.5), origin=(0.0, 0.0)):
    return garden.Drag(grove.blocks[0], "", sides, (0, 0), scale, moved, "1", origin=origin)


def test_a_block_moved_onto_the_stream_past_the_worlds_edge_is_refused_before_it_drops():
    grove = _grove_by_a_stream(20, 5, 40, 16)
    assert drop.refused(grove, _drag(grove, frozenset(), (200, 20))) == (
        "a road or the stream runs there"
    )


def test_a_block_resized_onto_the_stream_past_the_worlds_edge_is_refused_not_raised():
    grove = _grove_by_a_stream(220, 5, 40, 16)
    assert drop.refused(grove, _drag(grove, frozenset({"bottom"}), (0, 20)))


def test_a_drag_is_judged_in_the_panned_view_it_is_made_in():
    grove = _grove_by_a_stream(20, 23, 40, 5, seed=9)  # its bottom edge sits low in its box
    moved = (0, 2)  # to Plot(20, 25, 40, 5): clear of the stream unpanned, on it panned
    assert drop.refused(grove, _drag(grove, frozenset(), moved, (1.1, 0.8))) == ""
    panned = _drag(grove, frozenset(), moved, (1.1, 0.8), origin=(0.0, 2.0))
    assert drop.refused(grove, panned) == "a road or the stream runs there"
