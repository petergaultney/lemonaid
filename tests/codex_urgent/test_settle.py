import time

import pytest

from lemonaid.harness.codex import steering
from lemonaid.messages import codex_urgent, receipts, steered

from .shared import THREAD, steering_answers, switch, urgent_message


def _held(monkeypatch, outcome: steering.Steer = steering.Steer.UNSURE) -> str:
    switch(monkeypatch, True)
    steering_answers(monkeypatch, outcome)
    message = urgent_message()
    codex_urgent.deliver(THREAD, "Memory is low.", (message,), lambda text: None, lambda: None)
    return message


def _settles_as(monkeypatch, found: steering.Settled) -> None:
    monkeypatch.setattr(steering, "settle", lambda where, thread, client, turn: found)


@pytest.mark.parametrize("outcome", [steering.Steer.STEERED, steering.Steer.UNSURE])
def test_a_held_steer_its_turn_read_is_marked_and_never_queued(monkeypatch, outcome):
    message = _held(monkeypatch, outcome)
    _settles_as(monkeypatch, steering.Settled.IN)
    queued: list[tuple[str, str]] = []

    keep = codex_urgent.settle(lambda thread, text: queued.append((thread, text)))

    assert not keep and queued == [] and list(steered.unsettled()) == []
    assert receipts.receipt(message).startswith("steered ")


@pytest.mark.parametrize(
    "outcome", [steering.Steer.STEERED, steering.Steer.UNSURE], ids=["interrupted", "lost"]
)
def test_a_held_steer_that_missed_its_turn_is_queued_once(monkeypatch, outcome):
    message = _held(monkeypatch, outcome)
    _settles_as(monkeypatch, steering.Settled.OUT)
    queued: list[tuple[str, str]] = []

    first = codex_urgent.settle(lambda thread, text: queued.append((thread, text)))
    second = codex_urgent.settle(lambda thread, text: queued.append((thread, text)))

    assert not first and not second
    assert queued == [(THREAD, "Memory is low.")]
    assert receipts.receipt(message).startswith("delivered ")


def test_a_held_steer_whose_queue_fails_stays_held(monkeypatch):
    _held(monkeypatch)
    _settles_as(monkeypatch, steering.Settled.OUT)

    def fails(thread, text):
        raise RuntimeError("codex queue exited 1")

    assert codex_urgent.settle(fails)
    [held] = steered.unsettled()
    assert held.state is steered.State.SENT


def test_a_settle_cut_off_while_queueing_never_queues_again(monkeypatch):
    message = _held(monkeypatch)
    _settles_as(monkeypatch, steering.Settled.OUT)
    queued: list[tuple[str, str]] = []

    def stops(thread, text):
        queued.append((thread, text))
        raise SystemExit  # the service stops after Codex took the text

    with pytest.raises(SystemExit):
        codex_urgent.settle(stops)
    again = codex_urgent.settle(lambda thread, text: queued.append((thread, text)))

    assert not again and len(queued) == 1 and not codex_urgent.holding()
    assert receipts.receipt(message) == receipts.QUEUE_UNSETTLED


def test_an_unknown_steer_keeps_a_service_settling_for_a_day(monkeypatch):
    message = _held(monkeypatch)
    _settles_as(monkeypatch, steering.Settled.UNKNOWN)

    today = codex_urgent.settle(lambda thread, text: None)
    two_days_on = time.time() + 2 * 86400
    monkeypatch.setattr(time, "time", lambda: two_days_on)
    later = codex_urgent.settle(lambda thread, text: None)

    assert today and not later
    assert receipts.receipt(message) == receipts.STEER_UNSETTLED
