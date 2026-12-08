import pytest

from lemonaid.harness.codex import steering

from .shared import THREAD, TURN, daemon, turn, turns


@pytest.mark.parametrize(
    ("newest_first", "expected"),
    [
        ([turn(TURN, "inProgress")], steering.Settled.UNKNOWN),
        ([turn(TURN, "completed", [None, "lemonaid-abc"])], steering.Settled.IN),
        (
            [turn("turn-3", "inProgress", ["lemonaid-abc"]), turn(TURN, "completed")],
            steering.Settled.IN,
        ),
        ([turn("turn-3", "inProgress"), turn(TURN, "completed")], steering.Settled.UNKNOWN),
        ([turn("turn-3", "completed"), turn(TURN, "completed")], steering.Settled.OUT),
        ([turn("turn-9", "completed")], steering.Settled.UNKNOWN),
    ],
    ids=[
        "still running",
        "recorded in its turn",
        "recorded in a later turn",
        "a later turn still running",
        "every turn since ended without it",
        "its turn is not found",
    ],
)
def test_a_steer_is_settled_by_the_turns_since_it_was_sent(newest_first, expected):
    with daemon({"thread/turns/list": turns(*newest_first)}) as (address, _):
        assert steering.settle(address, THREAD, "lemonaid-abc", TURN) is expected


def test_a_steer_is_unknown_while_the_daemon_is_down(tmp_path):
    found = steering.settle(f"unix://{tmp_path}/none.sock", THREAD, "lemonaid-abc", TURN)

    assert found is steering.Settled.UNKNOWN
