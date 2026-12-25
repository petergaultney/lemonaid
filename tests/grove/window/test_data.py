import os
from pathlib import Path

import pytest

from lemonaid.config import load_config
from lemonaid.grove.layout import state, tangles
from lemonaid.grove.source import blocks, inputs, live
from lemonaid.grove.tui import drop, garden, tree_nudge
from lemonaid.grove.window import data
from tests.grove.shared import block, plot_data, stream_saved, tree

_EMPTY = inputs.Inputs(
    rows=[],
    cards={},
    memberships={},
    groups=[],
    pinned=frozenset(),
    emojis={},
    lemon_ids={},
    parents={},
    births={},
    hidden=frozenset(),
    numbers={},
)


def _grove(monkeypatch):
    monkeypatch.setattr(
        blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s"), tree("t")),)
    )
    state.save({"version": state.VERSION} | stream_saved({"a": plot_data(2, 2, 60, 14)}))
    live.fresh(load_config(), None)  # saves the trees' spots, as an open grove would have
    return data.load(load_config())


def test_a_dropped_tree_is_saved_where_it_was_dropped(monkeypatch):
    grove = _grove(monkeypatch)
    s = state.load()["trees"]["a"]["s"]
    x, y = s["x"] + 2, s["y"]

    assert data.plant(grove, "1", "s", x, y) == ""
    assert (state.load()["trees"]["a"]["s"]["x"], state.load()["trees"]["a"]["s"]["y"]) == (x, y)


def test_a_tree_dropped_off_its_block_is_refused_and_not_saved(monkeypatch):
    grove = _grove(monkeypatch)
    before = state.load()

    assert "off the block" in data.plant(grove, "1", "t", 500, 3)
    assert data.plant(grove, "9", "t", 3, 3) == "that tree is gone"
    assert state.load() == before


def _spots(grove):
    return {key: (s.cx, s.cy) for (_, key), s in grove.arrangement.trees.items()}


def test_trees_dropped_closer_than_the_terminal_grove_stands_them_stay_there(monkeypatch):
    grove = _grove(monkeypatch)
    block_a = grove.blocks[0]

    assert data.plant(grove, "1", "s", 20.25, 6.5) == ""
    assert data.plant(data.load(load_config()), "1", "t", 21.5, 6.75) == ""
    placed = data.load(load_config())
    assert tangles.tangled(block_a, placed.arrangement)  # by the terminal grove's own measure
    wanted = {"s": (20.25, 6.5), "t": (21.5, 6.75)}
    assert _spots(placed) == wanted
    assert _spots(live.fresh(load_config(), None)) == wanted  # an open terminal grove saves too
    assert _spots(data.load(load_config())) == wanted


def test_a_tree_the_window_placed_keeps_its_neighbor_in_place(monkeypatch):
    grove = _grove(monkeypatch)
    x, y = _spots(grove)["t"]

    assert data.plant(grove, "1", "s", x + 0.75, y) == ""
    assert _spots(live.fresh(load_config(), None)) == {"s": (x + 0.75, y), "t": (x, y)}


def _shows(monkeypatch, *trees):
    """The grove window's view of one 40 by 10 block of *trees*, with no packhouse."""
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", *trees),))
    Path(os.environ["LEMONAID_CONFIG"]).write_text("[tui]\ngrove_packhouse = false\n")
    if not state.path().exists():
        state.save(
            {"version": state.VERSION} | stream_saved({"a": plot_data(2, 2, 40, 10, seed=0)})
        )
    return live.fresh(load_config(), None)


@pytest.mark.parametrize("spot", [(20, -0.25), (1.25, 7.75), (37, 6)])
def test_a_tree_dropped_at_its_blocks_edge_stays_there(monkeypatch, spot):
    assert data.plant(_shows(monkeypatch, tree("t")), "1", "t", *spot) == ""

    assert _spots(_shows(monkeypatch, tree("t"))) == {"t": spot}
    assert _spots(data.load(load_config())) == {"t": spot}


def test_a_blocks_first_lead_leaves_a_tree_the_window_placed(monkeypatch):
    assert data.plant(_shows(monkeypatch, tree("t")), "1", "t", 37, 6) == ""

    after = _spots(_shows(monkeypatch, tree("t"), tree("head", lead=True)))
    assert after["t"] == (37, 6) and after["head"] != (37, 6)
    assert "window" not in state.load()["trees"]["a"][":lead"]


@pytest.mark.parametrize("key,stays", [("right", False), ("shift+up", False), ("left", True)])
def test_an_arrow_moves_a_tree_out_of_a_corner_the_terminal_grove_would_refuse(
    monkeypatch, key, stays
):
    assert data.plant(_shows(monkeypatch, tree("t")), "1", "t", 1.25, 7.75) == ""

    grove = _shows(monkeypatch, tree("t"))
    drag, problem = tree_nudge.nudged(
        grove, tree_nudge.start(grove, "1", "t"), tree_nudge.step(key)
    )
    assert bool(problem) == stays
    if stays:
        return

    state.update(drop.drop(grove, drag))
    x, y = 1 + drag.moved[0], 8 + drag.moved[1]
    assert _spots(_shows(monkeypatch, tree("t"))) == {"t": (x, y)}
    assert x > 1 and y < 8


def test_the_terminal_grove_moves_a_tree_the_window_placed_by_its_own_rule(monkeypatch):
    grove = _grove(monkeypatch)
    assert data.plant(grove, "1", "s", 20.25, 6.5) == ""

    grove = live.fresh(load_config(), None)
    drag = garden.Drag(grove.blocks[0], "s", frozenset(), (0, 0), (1.0, 1.0), moved=(2, 0))
    assert drop.refused(grove, drag) == ""
    state.update(drop.drop(grove, drag))
    spot = state.load()["trees"]["a"]["s"]
    assert (spot["x"], spot["y"]) == (22, 6) and "window" not in spot


def test_a_block_resized_around_a_tree_the_window_placed_keeps_it_on_its_ground(monkeypatch):
    grove = _grove(monkeypatch)
    assert data.plant(grove, "1", "s", 3.25, 6.5) == ""  # its crown past the block's left edge

    grove = data.load(load_config())
    assert data.reframe(grove, "1", ["left"], 1, 0) == ""
    assert _spots(data.load(load_config()))["s"] == (2.25, 6.5)
    moved = data.load(load_config())
    assert data.reframe(moved, "1", ["left"], 4, 0) == ""
    assert _spots(data.load(load_config()))["s"][0] > 0


def test_the_window_shows_what_grove_show_json_prints_with_colors_leads_and_landmarks(monkeypatch):
    shown = data.shown(_grove(monkeypatch))

    first = shown["blocks"][0]
    assert first["color"] == "#6495ed"
    assert {"lead", "size", "bay", "spot"} <= set(first["trees"][0])
    assert shown["stream"] and shown["roads"] == []
    assert shown["summary"] == "2 lemons on 2 trees · 0 mid-turn"
    assert "".join(text for text, *_ in shown["attention"]).strip()  # the terminal's chips, as runs
    assert all(
        color.startswith("#") and fill.startswith("#") for _, color, fill, _ in shown["attention"]
    )


def _stumped(monkeypatch):
    """A grove whose tree t has gone, leaving a bare tree, beside tree s."""
    _grove(monkeypatch)
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s")),))
    live.fresh(load_config(), None)
    return data.load(load_config())


def test_a_tree_whose_session_ended_shows_as_a_stump_with_its_name(monkeypatch):
    stumps = data.shown(_stumped(monkeypatch))["blocks"][0]["stumps"]
    assert [(s["key"], s["label"]) for s in stumps] == [("t", "t")]
    assert stumps[0]["spot"] == [state.load()["trees"]["a"]["t"][k] for k in ("x", "y")]


def test_a_bare_tree_moved_on_its_block_is_saved_there_and_one_dragged_off_it_is_cleared(
    monkeypatch,
):
    grove = _stumped(monkeypatch)
    t = state.load()["trees"]["a"]["t"]

    assert data.stump_refusal(grove, "1", "t", 2, 0) == ""
    assert data.stump_drop(grove, "1", "t", 2, 0) == ""
    moved = state.load()["trees"]["a"]["t"]
    assert (moved["x"], moved["y"]) == (t["x"] + 2, t["y"])

    assert data.stump_drop(data.load(load_config()), "1", "t", 0, 100) == ""
    assert "t" not in state.load()["trees"]["a"]


def test_a_bare_tree_dropped_on_a_tree_or_gone_is_refused_and_not_saved(monkeypatch):
    grove = _stumped(monkeypatch)
    before = state.load()
    s, t = before["trees"]["a"]["s"], before["trees"]["a"]["t"]

    assert (
        data.stump_drop(grove, "1", "t", s["x"] - t["x"], s["y"] - t["y"]) == "a tree stands there"
    )
    assert data.stump_refusal(grove, "1", "s", 1, 0) == "that bare tree is gone"
    assert state.load() == before


@pytest.mark.parametrize("moved", [(2, 0), (0, 100)], ids=["move", "clear"])
def test_a_bare_tree_whose_tree_came_back_during_the_drag_is_left_alone(monkeypatch, moved):
    grove = _stumped(monkeypatch)
    monkeypatch.setattr(
        blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s"), tree("t")),)
    )
    live.fresh(load_config(), None)  # another grove saves t standing again
    before = state.load()

    assert "No bare tree" in data.stump_drop(grove, "1", "t", *moved)
    assert state.load() == before


def test_a_tree_no_grove_has_saved_yet_can_be_dropped(monkeypatch):
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s")),))
    state.save({"version": state.VERSION} | stream_saved({"a": plot_data(2, 2, 60, 14)}))
    grove = data.load(load_config())  # read only: the tree's spot isn't saved
    standing = grove.arrangement.trees[("a", "s")]
    x, y = standing.cx + 2, standing.cy

    assert "s" not in state.load()["trees"].get("a", {})
    assert data.plant(grove, "1", "s", x, y) == ""
    assert (state.load()["trees"]["a"]["s"]["x"], state.load()["trees"]["a"]["s"]["y"]) == (x, y)


def test_a_block_moved_or_resized_is_saved_there(monkeypatch):
    grove = _grove(monkeypatch)

    assert data.reframe(grove, "1", [], 5, 2) == ""
    plot = state.load()["plots"]["a"]
    assert (plot["x"], plot["y"], plot["w"], plot["h"]) == (7, 4, 60, 14)

    assert data.reframe(data.load(load_config()), "1", ["right", "bottom"], 6, 3) == ""
    plot = state.load()["plots"]["a"]
    assert (plot["x"], plot["y"], plot["w"], plot["h"]) == (7, 4, 66, 17)


def test_a_block_moved_onto_the_stream_or_shrunk_too_far_is_refused_and_not_saved(monkeypatch):
    grove = _grove(monkeypatch)
    before = state.load()

    assert "stream" in data.reframe(grove, "1", [], 0, 20)
    assert "12 columns" in data.block_refusal(grove, "1", ["right"], -50, 0)
    assert data.block_refusal(grove, "9", [], 1, 1) == "that block is gone"
    assert state.load() == before


def test_a_block_no_grove_has_saved_yet_can_be_moved_and_resized(monkeypatch):
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s")),))
    grove = data.load(load_config())  # read only: no layout is saved
    was = grove.arrangement.plots["a"]

    assert not state.path().exists()
    assert data.reframe(grove, "1", [], 2, 0) == ""
    assert data.reframe(data.load(load_config()), "1", ["right"], 3, 0) == ""
    plot = state.load()["plots"]["a"]
    assert (plot["x"], plot["y"], plot["w"], plot["h"]) == (was.x + 2, was.y, was.w + 3, was.h)


def test_a_lead_tree_can_be_moved_farther_from_the_packhouse(
    monkeypatch,
):
    monkeypatch.setattr(
        blocks,
        "blocks",
        lambda *_args, **_kw: (
            block("west", "1", tree("one"), tree("head", lead=True)),
            block("", "0", tree("hq")),
        ),
    )
    house = plot_data(140, 15, 24, 7, roundness=12.0, seed=0, texture="house")
    state.save(
        {"version": state.VERSION} | stream_saved({"west": plot_data(10, 5, 90, 30), "": house})
    )
    live.fresh(load_config(), None)
    grove = data.load(load_config())
    head = grove.arrangement.trees[("west", "head")]
    away = (head.cx - 30, head.cy)  # the packhouse is to the east

    assert data.plant(grove, "1", "head", *away) == ""
    lead = data.load(load_config()).arrangement.trees[("west", "head")]
    assert (lead.cx, lead.cy) == away


def test_search_finds_lemons_as_the_terminal_grove_does_with_their_trees_letters(monkeypatch):
    grove = _grove(monkeypatch)

    found = data.search(grove, "t")
    assert [(m["digit"], m["key"], m["index"]) for m in found] == [("1", "t", 0)]
    assert found[0]["letter"] == grove.arrangement.trees[("a", "t")].letter
    assert data.search(grove, "  ") == []


def test_the_window_gets_each_trees_flip_key_line(monkeypatch):
    tree = data.shown(_grove(monkeypatch))["blocks"][0]["trees"][0]

    assert tree["stats"].startswith("0/1")


def test_open_ground_moves_and_resizes_like_a_block(monkeypatch):
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", tree("s")),))
    plots = {"a": plot_data(2, 2, 60, 14), "gone": plot_data(70, 2, 40, 12)}
    state.save({"version": state.VERSION} | stream_saved(plots))
    live.fresh(load_config(), None)  # marks the ended group's plot open
    grove = data.load(load_config())
    assert len(grove.arrangement.open) == 1

    assert data.block_refusal(grove, "open:0", [], 3, 0) == ""
    assert data.reframe(grove, "open:0", ["right"], 4, 0) == ""
    assert data.load(load_config()).arrangement.open[0].w == 44
    assert data.block_refusal(grove, "open:5", [], 1, 0) == "that block is gone"


def test_a_drop_in_a_window_saves_the_layout_in_the_mode_it_drew(monkeypatch):
    monkeypatch.setattr(
        blocks, "blocks", lambda *_args, **_kw: (block("", "0", tree("hq"), tree("misc")),)
    )
    Path(os.environ["LEMONAID_CONFIG"]).write_text("[tui]\ngrove_packhouse = true\n")
    live.fresh(load_config(), None)  # the packhouse, saved
    Path(os.environ["LEMONAID_CONFIG"]).write_text("[tui]\ngrove_packhouse = false\n")
    grove = data.load(load_config())  # previews without saving
    standing = grove.arrangement.trees[("", "hq")]

    assert data.plant(grove, "0", "hq", standing.cx + 1, standing.cy) == ""
    saved = state.load()
    assert saved["packhouse"] is False and saved["plots"][""]["texture"] != "house"
    assert saved["aside"]["plot"]["texture"] == "house"
    assert saved["trees"][""]["hq"]["x"] == standing.cx + 1


def test_a_reloader_reuses_its_caches_and_a_one_shot_load_does_not(monkeypatch):
    seen = []
    monkeypatch.setattr(
        inputs, "_read", lambda conn, config, source, caches: seen.append(caches) or _EMPTY
    )
    reload = data.reloader(load_config())
    reload()
    reload()
    data.load(load_config())

    assert seen[0] is seen[1]
    assert seen[2] is not seen[0]


def test_the_window_draws_each_status_in_the_colors_the_config_gives_it(monkeypatch, tmp_path):
    (tmp_path / "config.toml").write_text(
        '[[brief.statuses]]\nname = "blocked"\nfill = "#ffffff"\non_fill = "#000000"\n'
    )
    statuses = {s["name"]: s for s in data.shown(_grove(monkeypatch))["statuses"]}

    assert (statuses["blocked"]["fill"], statuses["blocked"]["on_fill"]) == ("#ffffff", "#000000")
    names = list(statuses)
    assert (names[0], names[-1]) == ("alert", "done")  # most urgent first
