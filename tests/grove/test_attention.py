"""Which unread lemons a group's unread count and age go by."""

import dataclasses

from lemonaid.grove.source import attention
from lemonaid.grove.tui import frame

from .shared import lemon, tree


def _unread(channel: str, **more) -> object:
    return dataclasses.replace(lemon(channel, **more), unread=True)


def test_a_tree_mate_counts_only_with_a_status():
    main, quiet, merging = attention.of_tree(
        (_unread("main"), _unread("quiet"), _unread("merging", status="merge"))
    )

    assert [main.counts_unread, quiet.counts_unread, merging.counts_unread] == [True, False, True]


def test_a_hidden_lemon_counts_only_with_a_status():
    hidden = dataclasses.replace(_unread("review"), hidden=True)
    blocked = dataclasses.replace(hidden, status="blocked")

    assert [each.counts_unread for each in attention.of_tree((hidden,))] == [False]
    assert [each.counts_unread for each in attention.of_tree((blocked,))] == [True]


def test_a_lemon_keeps_its_own_unread_mark():
    _, mate = attention.of_tree((_unread("main"), _unread("mate")))

    assert mate.unread


def test_the_summary_counts_only_the_lemons_that_count():
    grove = type("Grove", (), {})()
    grove.blocks = [
        type(
            "Block", (), {"trees": [tree("t", *attention.of_tree((_unread("a"), _unread("b"))))]}
        )()
    ]

    assert frame.summary(grove).endswith("1 unread")
