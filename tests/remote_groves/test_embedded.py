"""Which lemons of a connected grove are shown here, as that grove changes under the choices."""

import dataclasses

import pytest

from lemonaid.grove.layout.arrange import Arrangement
from lemonaid.grove.tui import picking
from lemonaid.grove.tui.frame import Grove
from lemonaid.inbox import db
from lemonaid.remote_groves import embedded, selections
from lemonaid.remote_groves.connections import Connection
from lemonaid.remote_groves.selections import Selection
from lemonaid.remote_groves.snapshots import Remote
from lemonaid.stand.push import pusher
from tests.grove.shared import block, lemon, tree

ORCHARD = Connection("g1", "https://orchard:8770", "Orchard")


def _lemon(called: str, **changes):
    made = lemon(f"claude:{called}", called)
    return dataclasses.replace(made, **{"lemon_id": f"{called}.work", **changes})


def _remote(blocks: dict[str, dict[str, list]], problem: str = "", connection=ORCHARD) -> Remote:
    """Blocks and trees whose lasting IDs are `uid-` and their names."""
    drawn = tuple(
        dataclasses.replace(
            block(
                name,
                str(n),
                *(dataclasses.replace(tree(k, *ls), uid=f"uid-{k}") for k, ls in trees.items()),
            ),
            uid=f"uid-{name}",
        )
        for n, (name, trees) in enumerate(blocks.items(), 1)
    )
    return Remote(
        connection, Grove(drawn, Arrangement({}, (), {}, {}, (), ()), {}), {}, 0.0, problem
    )


KEPT = Selection("g1", "lemon", "Mint.work", "Mint", "kept")
TREE = Selection("g1", "tree", "uid-pot", "pot", "trees")
BLOCK = Selection("g1", "block", "uid-herbs", "herbs", "blocks")


def _shown(remotes, *chosen) -> dict[str, str]:
    """The group each lemon shown is in, by its name; a lemon shown twice fails."""
    found = [(e.found.name, e.by.group_uid) for e in embedded.resolve(remotes, chosen).shown]
    assert len(found) == len(dict(found))
    return dict(found)


def test_nothing_chosen_shows_nothing():
    assert embedded.resolve([_remote({"herbs": {"pot": [_lemon("Mint")]}})], []) == ((), ())


def test_a_lemon_is_shown_once_where_the_narrowest_choice_puts_it():
    remote = _remote({"herbs": {"pot": [_lemon("Mint"), _lemon("Sage")], "bed": [_lemon("Dill")]}})
    everywhere = {"Mint": "kept", "Sage": "trees", "Dill": "blocks"}

    assert _shown([remote], BLOCK, TREE, KEPT) == everywhere
    assert _shown([remote], KEPT, TREE, BLOCK) == everywhere


def test_a_new_member_appears_and_stays_until_it_has_left_every_choice():
    mint, new = _lemon("Mint"), _lemon("New")
    in_tree = _remote({"herbs": {"pot": [mint, new]}, "roots": {}})
    in_block = _remote({"herbs": {"pot": [mint], "bed": [new]}, "roots": {}})
    outside = _remote({"herbs": {"pot": [mint]}, "roots": {"row": [new]}})
    keep = dataclasses.replace(KEPT, target="New.work")

    assert _shown([in_tree], TREE, BLOCK)["New"] == "trees"
    assert _shown([in_block], TREE, BLOCK)["New"] == "blocks"
    assert "New" not in _shown([outside], TREE, BLOCK)
    assert _shown([outside], TREE, BLOCK, keep)["New"] == "kept"


def test_a_rename_or_another_group_there_changes_nothing_here_and_a_like_name_is_not_it():
    moved = _lemon("Mint", brief_id="Renamed", name="renamed")
    other = _lemon("Other", brief_id="Mint", name="lemon claude:Mint")

    assert _shown([_remote({"roots": {"row": [moved, other]}})], KEPT) == {"Renamed": "kept"}


def test_offline_lemons_stay_but_do_not_count():
    grove = {"herbs": {"pot": [_lemon("Mint")]}}

    (online,) = embedded.resolve([_remote(grove)], [TREE]).shown
    (offline,) = embedded.resolve([_remote(grove, "refused")], [TREE]).shown

    assert (online.counts, offline.counts) == (True, False)


def test_a_choice_its_grove_no_longer_has_is_gone_and_one_of_a_grove_unread_is_not():
    elsewhere = dataclasses.replace(TREE, grove="g2")

    resolved = embedded.resolve([_remote({"herbs": {"bed": [_lemon("Dill")]}})], [TREE, elsewhere])

    assert (resolved.shown, [gone.by for gone in resolved.gone]) == ((), [TREE])


def test_the_same_lemon_id_on_another_grove_is_another_lemon():
    second = _remote(
        {"herbs": {"pot": [_lemon("Mint")]}}, connection=dataclasses.replace(ORCHARD, id="g2")
    )
    assert _shown([second], KEPT, TREE, BLOCK) == {}


def test_what_has_no_lasting_id_cannot_be_chosen():
    plain = _remote({"herbs": {"pot": [_lemon("Mint", lemon_id="")]}})
    (found,) = (e.found for e in embedded.resolve([plain], [TREE]).shown)

    assert embedded.of_lemon(found, "lemon", "") is None
    assert embedded.of_lemon(found, "tree", "trees") == TREE
    older = dataclasses.replace(found, block=dataclasses.replace(found.block, uid=""))
    assert embedded.of_lemon(older, "block", "") is None


@pytest.fixture
def conn(tmp_path):
    with db.connect(tmp_path / "lemonaid.db") as opened:
        yield opened


def test_choices_are_kept_in_order_moved_removed_and_forgotten(conn):
    selections.add(conn, [KEPT, TREE])
    selections.add(conn, [BLOCK, dataclasses.replace(KEPT, group_uid="moved")])
    assert selections.listed(conn) == [dataclasses.replace(KEPT, group_uid="moved"), TREE, BLOCK]

    selections.remove(conn, TREE)
    assert [s.kind for s in selections.listed(conn)] == ["lemon", "block"]

    selections.forget(conn, "g1")
    assert selections.listed(conn) == []


def test_what_a_grove_is_called_never_decides_who_may_change_its_lemons():
    for called in ("Orchard", "", "Meadow"):
        there = dataclasses.replace(lemon("far:g1:claude:m1", "MintLeaf"), grove=called)
        here = dataclasses.replace(lemon("claude:m1", "MintLeaf"), grove=called)
        theirs, own = (
            dataclasses.replace(tree("mint", each), grove=called) for each in (there, here)
        )

        assert (theirs.far, own.far) == (True, False)
        assert picking.refusal("rename", theirs) and not picking.refusal("remove", theirs)
        assert not picking.refusal("rename", own) and picking.refusal("remove", own)
        assert not pusher._lemons(Grove((block("herbs", "1", theirs),), None, {}))
        assert pusher._lemons(Grove((block("herbs", "1", own),), None, {}))
