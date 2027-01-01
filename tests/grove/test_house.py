import dataclasses
import itertools

import pytest

from lemonaid.grove.draw import canvas, colors, house
from lemonaid.grove.draw.plots import View
from lemonaid.grove.layout import arrange
from lemonaid.grove.tui import frame, keys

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


def _zoomed(
    count: int, width: int, height: int, lemons: int = 1, opened: str = "", selected: str = ""
):
    """A zoomed packhouse of *count* sessions: its lines, and where each session shown went."""
    sessions = [
        tree(f"s{i:02}", *(lemon(f"claude:s{i:02}.{n}") for n in range(lemons)))
        for i in range(count)
    ]
    packhouse = block("", "0", *sessions)
    found, _ = arrange.arrange((packhouse,), {"plots": {}, "trees": {}}, NOW)
    picture = canvas.blank(width, height)
    opened = opened and found.trees[("", opened)].letter
    drawn = house.zoomed(picture, packhouse, found, 0.0, None, opened, selected=selected)
    return canvas.plain_lines(picture), drawn


@pytest.mark.parametrize("size", [(120, 40), (80, 24), (70, 14), (80, 12), (80, 11), (80, 10)])
@pytest.mark.parametrize("lemons", [1, 4])
def test_a_zoomed_packhouse_keeps_every_bay_inside_and_counts_the_rest(size, lemons):
    width, height = size
    for count in (1, 3, 8, 17, 30):
        lines, drawn = _zoomed(count, width, height, lemons)
        bottom = next(i for i, line in enumerate(lines) if "╚" in line)
        taken = [(x, y, x + w, y + h) for x, y, w, h in drawn.values()]
        assert taken
        assert all(right < width - 3 and under <= bottom for _, _, right, under in taken), count
        for a, b in itertools.combinations(taken, 2):
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], count
        left_out = count - len(drawn)
        said = any(f"+{left_out} more" in line for line in lines[bottom - 1 : bottom + 1])
        assert said == (left_out > 0), count


def test_a_zoomed_packhouse_shows_sixteen_sessions_on_a_small_terminal():
    assert len(_zoomed(16, 120, 40)[1]) == 16


@pytest.mark.parametrize("height", [40, 10])
def test_the_opened_or_selected_session_is_shown_when_not_all_fit(height):
    usual = _zoomed(30, 120, height)[1]
    assert "s29" not in usual
    for shown in (
        _zoomed(30, 120, height, opened="s29")[1],
        _zoomed(30, 120, height, selected="claude:s29.0")[1],
    ):
        assert list(shown) == [*list(usual)[:-1], "s29"]


def test_sessions_past_the_last_letter_are_told_apart():
    usual = list(_zoomed(60, 120, 40)[1])
    assert usual == [f"s{i:02}" for i in range(len(usual))]
    assert list(_zoomed(60, 120, 40, selected="claude:s52.0")[1])[-1] == "s52"


def test_a_match_is_shown_as_the_search_moves_to_it():
    sessions = [tree(f"s{i:02}", lemon(f"claude:s{i:02}")) for i in range(30)]
    packhouse = block("", "0", *sessions)
    found, saved = arrange.arrange((packhouse,), {"plots": {}, "trees": {}}, NOW)
    grove = frame.Grove((packhouse,), found, saved)
    for chosen, key in ((8, "s28"), (9, "s29"), (18, "s28")):  # ten match
        where = keys.Where(search="claude:s2", chosen=chosen)
        picture = frame.render(grove, where, 120, 40, 0.0)
        assert any(f" {key} ─" in line for line in canvas.plain_lines(picture)), key


def test_bays_keep_their_places_until_one_would_cross_the_border():
    sessions = [tree(f"s{i}", lemon(f"claude:s{i}")) for i in range(4)]
    _, saved = arrange.arrange((block("", "0", *sessions),), {"plots": {}, "trees": {}}, NOW)
    left = block("", "0", sessions[0], sessions[3])
    found, _ = arrange.arrange((left,), saved, NOW + 60)
    rows = {
        height: house.zoomed(canvas.blank(80, height), left, found, 0.0, None, "")["s3"][1]
        for height in (26, 25)
    }
    assert rows == {26: 20, 25: 13}
