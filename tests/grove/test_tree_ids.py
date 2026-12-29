"""A tree's lasting ID follows its lemons, not its terminal's name."""

import dataclasses
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from lemonaid.grove.layout.arrange import Arrangement
from lemonaid.grove.model import Lemon
from lemonaid.grove.source import tree_ids
from lemonaid.grove.tui.frame import Grove
from lemonaid.inbox import db

from .shared import DAY, NOW, block, lemon, tree


@pytest.fixture(autouse=True)
def _database(tmp_path, monkeypatch):
    monkeypatch.setenv("LEMONAID_DB", str(tmp_path / "lemonaid.db"))


def _refused(*_args):
    raise sqlite3.OperationalError("database is locked")


def _lemon(letter: str) -> Lemon:
    grafted_onto = "claude:host" if letter.isupper() else ""
    return dataclasses.replace(lemon(f"claude:{letter.lower()}"), grafted_onto=grafted_onto)


def _grove(trees: dict[str, str], group: str = "herbs") -> Grove:
    """One whose *trees* hold these lemons, one letter each, a capital for one grafted on."""
    drawn = [tree(key, *(_lemon(c) for c in lemons)) for key, lemons in trees.items()]
    return Grove((block(group, "1", *drawn),), Arrangement({}, (), {}, {}, (), ()), {})


def _uids(trees: dict[str, str], now: float = NOW, group: str = "herbs") -> dict[str, str]:
    """Each tree's ID by its key."""
    return {t.key: t.uid for t in tree_ids.identified(_grove(trees, group), now).blocks[0].trees}


def test_a_tree_stays_itself_through_a_rename_a_loss_and_a_move_to_another_group():
    first = _uids({"mint": "ab", "sage": "c"})
    assert len({*first.values()}) == 2
    assert _uids({"basil": "ab", "sage": "c"}) == {"basil": first["mint"], "sage": first["sage"]}
    assert _uids({"basil": "b", "sage": "c"})["basil"] == first["mint"]
    assert _uids({"basil": "bd"}, group="spices")["basil"] == first["mint"]


def test_a_name_taken_over_by_other_lemons_is_another_tree():
    first = _uids({"mint": "a"})
    assert _uids({"mint": "z"})["mint"] != first["mint"]
    assert _uids({"thyme": "a", "mint": "z"})["thyme"] == first["mint"]


def test_two_trees_that_swap_names_keep_their_ids():
    first = _uids({"mint": "a", "sage": "b"})
    assert _uids({"mint": "b", "sage": "a"}) == {"mint": first["sage"], "sage": first["mint"]}


def test_a_split_tree_stays_itself_under_its_old_name():
    first = _uids({"mint": "ab"})
    split = _uids({"aloe": "a", "mint": "b"})
    assert split["mint"] == first["mint"] != split["aloe"]


@pytest.mark.parametrize("steps", [["aBCD"], ["aB", "aBC", "aBCD"]])
def test_a_tree_with_more_lemons_grafted_on_than_its_own_stays_itself(steps):
    first = _uids({"mint": "a", "sage": "bcd"})
    for mint in steps:
        left = "".join(c for c in "bcd" if c.upper() not in mint)
        assert _uids({"mint": mint, **({"sage": left} if left else {})})["mint"] == first["mint"]
    assert _uids({"mint": "a", "sage": "bcd"}) == first


def test_grafted_lemons_alone_in_their_block_keep_the_tree_they_came_from():
    first = _uids({"sage": "b"})
    assert _uids({"mint": "B"})["mint"] == first["sage"]
    assert _uids({"sage": "b"}) == first


def test_a_tree_whose_lemons_all_ended_comes_back_as_itself_for_a_while():
    first = _uids({"mint": "a", "sage": "b"})
    _uids({"sage": "b"}, NOW + 2 * DAY)
    assert _uids({"mint": "a", "sage": "b"}, NOW + 80 * DAY) == first
    _uids({"sage": "b"}, NOW + 200 * DAY)
    assert _uids({"mint": "a"}, NOW + 201 * DAY)["mint"] != first["mint"]


def test_a_tree_stays_itself_when_its_lemon_gets_a_brief_but_not_another_lemons_channel():
    def uid(channel: str, lemon_id: str) -> str:
        hanging = dataclasses.replace(lemon(channel), lemon_id=lemon_id)
        blocks = (block("herbs", "1", tree("mint", hanging)),)
        grove = Grove(blocks, Arrangement({}, (), {}, {}, (), ()), {})
        return tree_ids.identified(grove, NOW).blocks[0].trees[0].uid

    first = uid("claude:a", "")
    assert uid("claude:a", "Ada.work") == first
    assert uid("claude:b", "Ada.work") == first
    assert uid("claude:b", "Bea.work") != first


def test_one_terminals_trees_in_two_blocks_are_two_trees():
    blocks = (
        block("herbs", "1", tree("mint", lemon("claude:a"))),
        block("spices", "2", tree("mint", lemon("claude:b"))),
    )
    grove = Grove(blocks, Arrangement({}, (), {}, {}, (), ()), {})
    first, second = tree_ids.identified(grove, NOW).blocks
    assert first.trees[0].uid != second.trees[0].uid


def test_an_unchanged_grove_writes_nothing():
    _uids({"mint": "a"})
    with db.connect() as conn:
        before = conn.execute("PRAGMA data_version").fetchone()[0]
        _uids({"mint": "a"}, NOW + 60)
        assert conn.execute("PRAGMA data_version").fetchone()[0] == before


def test_reloads_at_once_agree_on_a_new_trees_id():
    _uids({"sage": "z"})
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lambda _: _uids({"mint": "a"})["mint"], range(24)))
    assert len({*found}) == 1


def test_while_ids_cant_be_saved_no_tree_has_one_and_then_each_has_its_own_again(monkeypatch):
    was = _uids({"mint": "ac"})
    with monkeypatch.context() as failing:
        failing.setattr(db, "connect", _refused)
        assert _uids({"mint": "ab", "sage": "c"}) == {"mint": "", "sage": ""}

    ids = _uids({"mint": "ab", "sage": "c"})
    assert ids["mint"] == was["mint"]
    assert ids["sage"] not in ("", ids["mint"])


def test_a_live_tree_keeps_its_id_over_an_ended_one_that_its_lemon_was_in():
    for a, b in ("ab", "cd", "ef", "gh", "ij", "kl"):  # as IDs are random, one could pass by luck
        mint = _uids({"mint": a, "sage": b}, NOW)["mint"]
        assert _uids({"mint": a + b}, NOW + 1) == {"mint": mint}
        assert _uids({"thyme": b}, NOW + 2) == {"thyme": mint}
        assert _uids({"thyme": b}, NOW + 3) == {"thyme": mint}
