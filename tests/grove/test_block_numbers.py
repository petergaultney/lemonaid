from lemonaid import groups
from lemonaid.grove.layout import state
from lemonaid.grove.source import block_numbers
from lemonaid.inbox import db
from tests.grove.shared import block


def test_a_home_group_is_saved_and_cleared_and_a_group_must_exist():
    with db.connect() as conn:
        groups.store.create(conn, "ada")
    assert block_numbers.set_home("ada") == '"ada" is in the home block'
    assert state.load()["home"] == "ada"
    assert block_numbers.set_home("nobody") == "No group named 'nobody'"
    assert block_numbers.set_home("") == "the home block holds only lemons in no group"
    assert "home" not in state.load()


def _groups(*names: str) -> None:
    with db.connect() as conn:
        for name in names:
            groups.store.create(conn, name)


def _digits() -> dict[str, int]:
    return {name: r["digit"] for name, r in state.load()["digits"].items()}


def test_renumbering_trades_two_live_groups_and_the_inbox_order_follows():
    _groups("a", "b", "c")
    found = (block("a", "1"), block("b", "2"), block("c", "3"), block("", "0"))
    assert block_numbers.renumber(found, "2", -1) == '"b" is block 1'
    assert _digits() == {"a": 2, "b": 1, "c": 3}
    with db.connect() as conn:
        assert [g.name for g in groups.store.all_groups(conn)] == ["b", "a", "c"]


def test_renumbering_stops_at_the_ends_and_leaves_lemons_in_no_group_alone():
    _groups("a", "b")
    found = (block("a", "1"), block("b", "2"), block("", "0"))
    assert block_numbers.renumber(found, "2", 1) == "block 2 is already last"
    assert block_numbers.renumber(found, "1", -1) == "block 1 is already first"
    assert block_numbers.renumber(found, "0", -1) == "only a group's block has a number to change"


def test_renumbering_into_a_gap_takes_the_digit_and_swaps_nothing():
    _groups("a", "b", "c")
    found = (block("a", "1"), block("b", "2"), block("c", "4"))
    assert block_numbers.renumber(found, "4", -1) == '"c" is block 3'
    assert _digits() == {"a": 1, "b": 2, "c": 3}
    with db.connect() as conn:
        assert [g.name for g in groups.store.all_groups(conn)] == ["a", "b", "c"]


def test_renumbering_onto_a_resting_groups_digit_takes_it_from_that_group():
    _groups("a", "b", "c")
    state.update(lambda saved: saved | {"digits": {"gone": {"digit": 3, "live": 1.0}}})
    found = (block("a", "1"), block("b", "2"), block("c", "4"))
    assert block_numbers.renumber(found, "4", -1, now=1.0) == '"c" is block 3'
    assert "gone" not in _digits()
