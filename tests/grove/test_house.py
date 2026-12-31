import dataclasses
import itertools

import pytest

from lemonaid.grove.draw import canvas, colors, house
from lemonaid.grove.draw.plots import View
from lemonaid.grove.layout import arrange

from . import shared
from .shared import NOW, block, lemon


def tree(key: str, *lemons):
    """A bay whose lemon is named for its key, so the bay reads as the key."""
    return shared.tree(key, *(lemons or (dataclasses.replace(lemon(f"claude:{key}"), name=key),)))


def _bay_b(packhouse, saved, now, zoomed: bool):
    """Where tree b's bay starts, and the layout saved after drawing it."""
    found, saved = arrange.arrange((packhouse,), saved, now)
    picture = canvas.blank(200, 60)
    if zoomed:
        house.zoomed(picture, packhouse, found, 0.0, None, "")
    else:
        house.draw(picture, packhouse, found, View(0, 0, 1.0, 1.0), 0.0, lambda _: 0.0)
    target = ("0", found.trees[("", "b")].letter)
    first = next(
        (x, y)
        for y, row in enumerate(picture.rows)
        for x, cell in enumerate(row)
        if cell.target == target
    )
    return first, saved


def test_a_bay_keeps_its_place_when_an_earlier_session_leaves():
    for zoomed in (False, True):
        before, saved = _bay_b(
            block("", "0", tree("a"), tree("b")), {"plots": {}, "trees": {}}, NOW, zoomed
        )
        after, _ = _bay_b(block("", "0", tree("b")), saved, NOW + 60, zoomed)
        assert before == after, zoomed


def test_bays_keep_their_rows_when_the_largest_session_leaves():
    big = tree("a", *(lemon(f"claude:a{i}") for i in range(9)))
    for zoomed in (False, True):
        before, saved = _bay_b(
            block("", "0", big, tree("b"), tree("c")), {"plots": {}, "trees": {}}, NOW, zoomed
        )
        after, _ = _bay_b(block("", "0", tree("b"), tree("c")), saved, NOW + 60, zoomed)
        assert before == after, zoomed


def test_a_new_session_takes_a_free_bay_and_moves_no_other():
    for zoomed in (False, True):
        before, saved = _bay_b(block("", "0", tree("b")), {"plots": {}, "trees": {}}, NOW, zoomed)
        after, _ = _bay_b(block("", "0", tree("a"), tree("b")), saved, NOW + 60, zoomed)
        assert before == after, zoomed


def _bays(saved, now, *keys: str):
    found, saved = arrange.arrange((block("", "0", *(tree(k) for k in keys)),), saved, now)
    return {key: found.trees[("", key)].bay for key in keys}, saved


def test_a_session_that_comes_back_to_a_taken_bay_moves_and_its_taker_stays():
    _, saved = _bays({"plots": {}, "trees": {}}, NOW, "a", "b", "c", "e")
    _, saved = _bays(saved, NOW + 60, "a", "b", "c")
    _, saved = _bays(saved, NOW + 120, "a", "c")
    taken, saved = _bays(saved, NOW + 180, "a", "c", "d")
    assert taken == {"a": 0, "c": 2, "d": 1}
    back, saved = _bays(saved, NOW + 240, "a", "b", "c", "d")
    assert back == {"a": 0, "b": 4, "c": 2, "d": 1}  # clear of e's too, which only just left
    assert _bays(saved, NOW + 300, "a", "b", "c", "d")[0] == back


@pytest.mark.parametrize(
    ("before", "views"),
    [
        (("abe", "ab", "b", "bd"), ("ab", "bd", "ad")),
        (("abe", "ab"), ("acef", "abcdf", "abde")),
    ],
)
def test_views_showing_different_sessions_settle_on_their_bays(before, views):
    saved: dict = {"plots": {}, "trees": {}}
    times = itertools.count(NOW, 60)
    for shown in before:
        _, saved = _bays(saved, next(times), *shown)
    passes = []
    for _ in range(5):
        drawn = []
        for shown in views:
            bays, saved = _bays(saved, next(times), *shown)
            drawn.append(bays)
        passes.append(drawn)
    assert passes[2] == passes[3] == passes[4]


def test_sessions_saved_in_one_bay_are_given_one_each():
    _, saved = _bays({"plots": {}, "trees": {}}, NOW, "a", "b", "c")
    saved["trees"][""]["c"]["bay"] = 1
    assert _bays(saved, NOW + 60, "a", "b", "c")[0] == {"a": 0, "b": 1, "c": 2}


def test_a_big_session_lists_five_rows_ending_with_how_many_more():
    big = tree("b", *(lemon(f"claude:b{i}") for i in range(9)))
    found, _ = arrange.arrange((block("", "0", big),), {"plots": {}, "trees": {}}, NOW)
    picture = canvas.blank(200, 60)
    house.zoomed(picture, block("", "0", big), found, 0.0, None, "")
    shown = "\n".join(canvas.plain_lines(picture))
    assert "+5 more" in shown and "claude:b4" not in shown


def test_bays_keep_their_rows_on_a_small_screen_when_the_last_bay_leaves():
    sessions = [tree(k, *(lemon(f"claude:{k}{i}") for i in range(3))) for k in "abcdef"]

    def where_b(packhouse, saved, now):
        found, saved = arrange.arrange((packhouse,), saved, now)
        picture = canvas.blank(120, 40)
        house.zoomed(picture, packhouse, found, 0.0, None, "")
        target = ("0", found.trees[("", "b")].letter)
        return next(
            (x, y)
            for y, row in enumerate(picture.rows)
            for x, c in enumerate(row)
            if c.target == target
        ), saved

    before, saved = where_b(block("", "0", *sessions), {"plots": {}, "trees": {}}, NOW)
    after, _ = where_b(block("", "0", *sessions[:-1]), saved, NOW + 60)
    assert before == after


def test_a_bay_shows_its_main_lemons_emoji_after_its_key_and_its_pin_before_it():
    packhouse = block(
        "",
        "0",
        tree("b", dataclasses.replace(lemon("claude:b"), name="b", emoji="🌎", pinned=True)),
    )
    found, _ = arrange.arrange((packhouse,), {"plots": {}, "trees": {}}, NOW)
    picture = canvas.blank(200, 60)
    house.draw(picture, packhouse, found, View(0, 0, 1.0, 1.0), 0.0, lambda _: 0.0)
    assert any("▐ 0b  🌎 b" in line for line in canvas.plain_lines(picture))


def test_a_bay_with_no_status_caps_its_key_as_a_trees_tag_does():
    packhouse = block("", "0", tree("b"))
    found, _ = arrange.arrange((packhouse,), {"plots": {}, "trees": {}}, NOW)
    picture = canvas.blank(200, 60)
    house.draw(picture, packhouse, found, View(0, 0, 1.0, 1.0), 0.0, lambda _: 0.0)
    cap = next(cell for row in picture.rows for cell in row if cell.char == "b" and cell.bold)
    assert (cap.fg, cap.bg) == (colors.TAG, colors.TEXT)


def _drawn(sessions, saved, now, height: int):
    """The lines of a packhouse `height` rows tall (roof to bottom border) and its layout."""
    packhouse = block("", "0", *sessions)
    found, saved = arrange.arrange((packhouse,), saved, now)
    plot = found.plots[""]
    found.plots[""] = dataclasses.replace(plot, h=height)
    picture = canvas.blank(200, 60)
    house.draw(picture, packhouse, found, View(plot.x, plot.y, 1.0, 1.0), 0.0, lambda _: 0.0)
    return [line.strip() for line in canvas.plain_lines(picture) if line.strip()], saved


def test_the_bays_never_draw_over_the_bottom_border():
    sessions = [tree(k) for k in "abcdef"]
    for height in range(5, 16):
        lines, _ = _drawn(sessions, {"plots": {}, "trees": {}}, NOW, height)
        assert len(lines) <= height, height
        assert set(lines[-1]) <= set("╚═╝▐▌"), (height, lines[-1])


def test_a_short_packhouse_packs_its_bays_and_counts_the_rest():
    sessions = [tree(k) for k in "abcdef"]
    lines, _ = _drawn(sessions, {"plots": {}, "trees": {}}, NOW, 8)
    assert sum(line.startswith("║  0") for line in lines) == 4
    assert any("+" in line and "more" in line for line in lines)


def test_sessions_pack_onto_lines_past_a_gap_in_the_bay_numbers():
    sessions = [tree(k) for k in "abcdef"]
    _, saved = _drawn(sessions, {"plots": {}, "trees": {}}, NOW, 12)
    lines, _ = _drawn([sessions[0], sessions[5]], saved, NOW + 60, 6)
    shown = "\n".join(lines)
    assert " a" in shown and " f" in shown and "more" not in shown
