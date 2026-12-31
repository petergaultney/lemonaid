"""What must hold for any grove, checked over many seeded random ones as they change.

Each scenario lays out a grove, then lets sessions arrive, leave, grow and be renamed over
several arrangements, saving the layout between them as the inbox does.
"""

import dataclasses
import functools
import itertools
import random

import pytest

from lemonaid.grove.draw import canvas, scene_parts
from lemonaid.grove.layout import arrange, new_spots, room
from lemonaid.grove.model import Block, Lemon, Tree
from lemonaid.grove.tui import keys
from lemonaid.grove.tui.frame import Grove, render

from .shared import NOW, lemon

_WORDS = ["stray", "Stray", "spatial", "Spatial", "élan", "inbox", "cards", "s", "lemon", "Lead"]
_KEYS = ["~lead", ":x", "sess", "billing/core", "billing/ops", "edi/837", "q", "Q"]
_LETTERS = set("abcdefghijklmnopqrstuvwxyz")


def _name(rng: random.Random) -> str:
    return " ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 3)))


def _tree(rng: random.Random, key: str, lead: bool, serial: list[int]) -> Tree:
    def one() -> Lemon:
        serial[0] += 1
        made = lemon(f"claude:{key}-{serial[0]}", born=NOW - rng.randint(0, 5) * 86400)
        if rng.random() < 0.4:
            made = dataclasses.replace(made, name=_name(rng), named=True)
        return made

    return Tree(key, key, tuple(one() for _ in range(rng.randint(1, 6))), lead)


def _blocks(rng: random.Random, trees: dict[str, dict[str, Tree]]) -> tuple[Block, ...]:
    return tuple(
        Block(name, str(i) if name else "0", "#6495ed", tuple(group.values()))
        for i, (name, group) in enumerate(trees.items(), start=1)
        if group
    )


def _change(
    rng: random.Random,
    trees: dict[str, dict[str, Tree]],
    gone: dict[str, dict[str, Tree]],
    serial: list[int],
    returning: bool,
) -> None:
    for name, group in trees.items():
        left = gone.setdefault(name, {})
        back = [key for key in left if returning and rng.random() < 0.4]
        for key in list(group):
            if rng.random() < 0.15 and not group[key].lead:
                left[key] = group.pop(key)  # a session ends
            elif rng.random() < 0.2:
                grown = _tree(rng, key, group[key].lead, serial)
                group[key] = dataclasses.replace(grown, lemons=group[key].lemons + grown.lemons[:2])
        if rng.random() < 0.4:
            key = f"{rng.choice(_KEYS)}-{name}-{serial[0]}"
            group[key] = _tree(rng, key, False, serial)  # a session starts
        for key in back:
            group[key] = left.pop(key)  # one that ended before comes back


@functools.cache  # each test reads the same scenarios; building them is the slow part
def _steps(seed: int, returning: bool = False) -> tuple[tuple[Grove, dict], ...]:
    rng = random.Random(seed)
    serial = [0]
    trees: dict[str, dict[str, Tree]] = {}
    for name in [f"group {i}" for i in range(rng.randint(1, 4))] + [""]:
        keys_here = rng.sample(_KEYS, rng.randint(1, 5))
        lead = rng.choice(keys_here) if name and rng.random() < 0.7 else ""
        trees[name] = {
            f"{key}-{name}": _tree(rng, f"{key}-{name}", key == lead, serial) for key in keys_here
        }
    gone: dict[str, dict[str, Tree]] = {}
    saved: dict = {"plots": {}, "trees": {}}
    steps = []
    for step in range(7 if returning else 5):
        found = _blocks(rng, trees)
        arrangement, saved = arrange.arrange(found, saved, NOW + step * 3600)
        steps.append((Grove(found, arrangement, saved), saved))
        _change(rng, trees, gone, serial, returning)
    return tuple(steps)


def _scenario(seed: int) -> tuple[Grove, ...]:
    return tuple(grove for grove, _ in _steps(seed))


SEEDS = range(25)


@pytest.mark.parametrize("seed", SEEDS)
def test_every_lemon_has_its_own_key_and_the_key_reaches_it(seed):
    for grove in _scenario(seed):
        names = keys.names(grove.blocks, grove.arrangement)
        lemons = [m.channel for b in grove.blocks for t in b.trees for m in t.lemons]
        assert sorted(names) == sorted(lemons)
        assert len(set(names.values())) == len(names), names
        for channel, key in names.items():
            where, chosen = keys.Where(), ""
            for character in key:
                where, chosen = keys.step(where, character, grove.blocks, grove.arrangement)
            assert chosen == channel, (key, channel)


@pytest.mark.parametrize("seed", SEEDS)
def test_tree_letters_are_lowercase_unique_and_l_is_the_lead(seed):
    for grove in _scenario(seed):
        for block in grove.blocks:
            letters = [grove.arrangement.trees[(block.name, t.key)].letter for t in block.trees]
            assert set(letters) <= _LETTERS, letters
            assert len(set(letters)) == len(letters), letters
            for tree, letter in zip(block.trees, letters, strict=True):
                assert (letter == "l") == tree.lead, (tree.key, letter)


@pytest.mark.parametrize("seed", SEEDS)
def test_a_tree_that_stays_keeps_its_place_letter_and_bay(seed):
    groves = _scenario(seed)
    for before, after in itertools.pairwise(groves):
        for (group, key), was in before.arrangement.trees.items():
            now = after.arrangement.trees.get((group, key))
            if now is None:
                continue

            # On the ground: a plot that grows left or up moves its corner, not its trees.
            then_plot, now_plot = before.arrangement.plots[group], after.arrangement.plots[group]
            assert (now_plot.x + now.cx, now_plot.y + now.cy, now.letter, now.bay) == (
                then_plot.x + was.cx,
                then_plot.y + was.cy,
                was.letter,
                was.bay,
            )


@pytest.mark.parametrize("seed", SEEDS)
def test_a_tree_stands_on_another_only_in_a_block_with_no_room_for_it(seed):
    for grove, saved in _steps(seed):
        for block in grove.blocks:
            plot = grove.arrangement.plots[block.name]
            if plot.texture == "house":
                continue  # the packhouse draws bays, not trees

            stands = {t.key: grove.arrangement.trees[(block.name, t.key)] for t in block.trees}
            tangled = room.tangled(
                (t, room.footprint(t, s.label, s.letter, s.size, s.cx, s.cy))
                for t in sorted(block.trees, key=lambda t: (not t.lead, t.born, t.key))
                for s in [stands[t.key]]
            )
            spots = saved["trees"][block.name]
            for tree, _ in tangled:
                s = stands[tree.key]
                others = {k: v for k, v in spots.items() if k != tree.key}
                assert (
                    new_spots.clear_spot(tree, s.label, s.letter, s.size, plot, others) is None
                ), (
                    block.name,
                    tree.key,
                )


@pytest.mark.parametrize("seed", SEEDS[:8])
@pytest.mark.parametrize("size", [(210, 62), (120, 40)])
def test_every_tree_shows_its_letter_where_a_click_reaches_it(seed, size):
    for grove in _scenario(seed)[::2]:
        whole = (
            [keys.Where()] if not scene_parts.pans(canvas.blank(*size), grove.arrangement) else []
        )
        views = [*whole, *(keys.Where(block=b.digit, digits=b.digit) for b in grove.blocks)]
        for where in views:
            picture = render(grove, where, *size, 0.5)
            shown = {
                (cell.target, cell.char)
                for row in picture.rows
                for cell in row
                if len(cell.target) == 2
            }
            for block in grove.blocks:
                if where.block and where.block != block.digit:
                    continue
                for tree in block.trees:
                    letter = grove.arrangement.trees[(block.name, tree.key)].letter
                    target = (block.digit, letter)
                    assert (target, letter) in shown, (where.block or "overview", tree.key)


def _hidden_letters(grove: Grove, digit: str, size: tuple[int, int], lists: dict) -> list[str]:
    picture = render(grove, keys.Where(block=digit, digits=digit), *size, 0.5, lists=lists)
    shown = {(cell.target, cell.char) for row in picture.rows for cell in row}
    block = next(b for b in grove.blocks if b.digit == digit)
    letters = {t.key: grove.arrangement.trees[(block.name, t.key)].letter for t in block.trees}
    return [key for key, letter in letters.items() if ((digit, letter), letter) not in shown]


@pytest.mark.parametrize("seed", SEEDS)
def test_a_zoomed_blocks_letters_all_show_at_every_step_as_its_lists_stay_put(seed):
    lists: dict = {}  # where the lists went, kept across steps as the grove keeps it
    for step, grove in enumerate(_scenario(seed)):
        for block in grove.blocks:
            assert _hidden_letters(grove, block.digit, (120, 40), {}) == [], (step, block.name)
            assert _hidden_letters(grove, block.digit, (120, 40), lists) == [], (step, block.name)


@pytest.mark.parametrize("seed", SEEDS)
def test_every_letter_in_a_zoomed_block_shows_when_sessions_come_back(seed):
    for step, (grove, _) in enumerate(_steps(seed, returning=True)):
        for block in grove.blocks:
            assert _hidden_letters(grove, block.digit, (210, 62), {}) == [], (step, block.name)


def test_a_scenario_is_the_same_every_time():
    first, again = (tuple(g for g, _ in _steps.__wrapped__(7)) for _ in range(2))
    assert [g.arrangement.trees for g in first] == [g.arrangement.trees for g in again]
    assert canvas.plain_lines(render(first[0], keys.Where(), 160, 48, 0.5)) == canvas.plain_lines(
        render(again[0], keys.Where(), 160, 48, 0.5)
    )


@pytest.mark.parametrize("seed", SEEDS)
def test_every_tree_is_drawn_inside_its_block(seed):
    """Every cell a tree draws in the grove view, crown, trunk and tag, is inside its block's
    outline box, but for a crown rising above its top: a tree drawn on open ground or another
    block reads as belonging to neither.
    """
    for grove in _scenario(seed):
        picture = render(grove, keys.Where(), 210, 62, 0.5)
        view = scene_parts.grove_view((210, 62), grove.arrangement)
        for block in grove.blocks:
            plot = grove.arrangement.plots[block.name]
            if plot.texture == "house":
                continue  # the packhouse draws bays, not trees

            x0, y0 = view.screen(plot.x, plot.y)
            x1, y1 = view.screen(plot.x + plot.w, plot.y + plot.h)
            # A crown may rise above its block's top, so long as its middle is on the block.
            rising = {
                grove.arrangement.trees[(block.name, t.key)].letter
                for t in block.trees
                if grove.arrangement.trees[(block.name, t.key)].cy >= 0
            }
            outside = {
                (cell.target, col, row)
                for row, cells in enumerate(picture.rows)
                for col, cell in enumerate(cells)
                if len(cell.target) == 2
                and cell.target[0] == block.digit
                and not (x0 - 1 <= col <= x1 and y0 - 1 <= row <= y1)
                and not (row < y0 and x0 - 1 <= col <= x1 and cell.target[1] in rising)
            }
            assert not outside, (block.name, sorted(outside)[:5])
