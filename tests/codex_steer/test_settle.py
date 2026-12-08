import pytest

from lemonaid.harness.codex import steering
from lemonaid.messages import codex_steer

from .shared import THREAD, settles_as

STEERED = codex_steer.Steered("unix://", THREAD, "turn-2", "lemonaid-abc", "Memory is low.")


@pytest.mark.parametrize(
    ("found", "done", "queued"),
    [
        (steering.Settled.IN, True, []),
        (steering.Settled.OUT, True, ["Memory is low."]),
        (steering.Settled.RUNNING, False, []),
    ],
    ids=["read", "missed", "still running"],
)
def test_a_steer_is_settled_by_its_turns(monkeypatch, found, done, queued):
    settles_as(monkeypatch, found)
    sent: list[str] = []

    assert codex_steer.settled(STEERED, sent.append) is done
    assert sent == queued


def test_waiting_on_a_steer_checks_until_its_turn_settles_it(monkeypatch):
    settles_as(
        monkeypatch, steering.Settled.RUNNING, steering.Settled.RUNNING, steering.Settled.OUT
    )
    pauses: list[float] = []
    queued: list[str] = []

    codex_steer.wait(STEERED, queued.append, pauses.append)

    assert pauses == [codex_steer.CHECK_EVERY] * 2 and queued == ["Memory is low."]


def test_a_held_steer_is_kept_until_released():
    codex_steer.hold("m1", STEERED)

    assert codex_steer.held("m1") == STEERED and not codex_steer.due("m1")

    codex_steer.release("m1")

    assert codex_steer.held("m1") is None and codex_steer.due("m1")


def test_an_unreadable_steer_record_sends_its_message_again():
    codex_steer.hold("m1", STEERED)
    codex_steer._path("m1").write_text("{not json")

    assert codex_steer.held("m1") is None
