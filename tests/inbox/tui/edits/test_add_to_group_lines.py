"""What the `+` picker lists: drawn groups, and inactive ones when typed for or shown with Tab."""

import pytest

from lemonaid.groups.store import Group
from lemonaid.inbox.tui.edits import add_to_group_picker
from lemonaid.inbox.tui.edits.add_to_group_picker import Kind, Line


def _group(i: int, name: str, members: tuple[str, ...]) -> Group:
    return Group(i, name, float(i), members)


def test_split_keeps_inbox_order_and_leaves_out_the_lemons_groups_and_empty_ones():
    all_groups = [
        _group(1, "metrics", ("old",)),
        _group(2, "work", ("other",)),
        _group(3, "mine", ("me", "other")),
        _group(4, "empty", ()),
        _group(5, "explore", ("old",)),
        _group(6, "review", ("other",)),
    ]

    assert add_to_group_picker.split(all_groups, {"work", "review", "mine"}, "me") == (
        ["work", "review"],
        ["metrics", "explore"],
    )


_DRAWN = ["Relay", "Review"]
_INACTIVE = ["metrics", "explore"]


def test_with_inactive_hidden_and_nothing_typed_only_drawn_groups_are_listed():
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, "", False) == [
        Line(Kind.DRAWN, "Relay"),
        Line(Kind.DRAWN, "Review"),
    ]


@pytest.mark.parametrize("typed", [" ", "   "])
def test_typed_space_counts_as_nothing_typed(typed):
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, typed, False) == add_to_group_picker.lines(
        _DRAWN, _INACTIVE, "", False
    )


def test_typed_text_lists_drawn_then_inactive_matches_then_a_new_group():
    assert add_to_group_picker.lines(["Review"], ["revamp"], "rev", False) == [
        Line(Kind.DRAWN, "Review"),
        Line(Kind.INACTIVE, "revamp"),
        Line(Kind.NEW, "rev"),
    ]


def test_with_inactive_shown_a_divider_comes_before_the_inactive_groups():
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, "", True) == [
        Line(Kind.DRAWN, "Relay"),
        Line(Kind.DRAWN, "Review"),
        Line(Kind.DIVIDER),
        Line(Kind.INACTIVE, "metrics"),
        Line(Kind.INACTIVE, "explore"),
    ]


def test_with_inactive_shown_typing_narrows_both_lists():
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, "re", True) == [
        Line(Kind.DRAWN, "Relay"),
        Line(Kind.DRAWN, "Review"),
        Line(Kind.DIVIDER),
        Line(Kind.INACTIVE, "explore"),
        Line(Kind.NEW, "re"),
    ]


def test_no_divider_without_an_inactive_line():
    assert Line(Kind.DIVIDER) not in add_to_group_picker.lines(_DRAWN, _INACTIVE, "rel", True)
    assert Line(Kind.DIVIDER) not in add_to_group_picker.lines(_DRAWN, [], "", True)


def test_an_inactive_groups_exact_name_offers_no_new_group():
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, " metrics ", False) == [
        Line(Kind.INACTIVE, "metrics")
    ]


def test_a_new_group_is_offered_for_another_spelling():
    assert add_to_group_picker.lines(_DRAWN, _INACTIVE, "Metrics", False) == [
        Line(Kind.INACTIVE, "metrics"),
        Line(Kind.NEW, "Metrics"),
    ]
