import pytest

from lemonaid.harness.codex import steering
from lemonaid.messages import codex_urgent, receipts, steered

from .shared import THREAD, steering_answers, switch, urgent_message


def test_a_steered_message_is_held_until_its_turn_reads_it(monkeypatch):
    switch(monkeypatch, True)
    sent = steering_answers(monkeypatch)
    message = urgent_message()
    queued: list[str] = []
    settlers: list[bool] = []

    outcome = codex_urgent.deliver(
        THREAD, "Memory is low.", (message,), queued.append, lambda: settlers.append(True)
    )

    [held] = steered.unsettled()
    assert outcome is steering.Steer.STEERED
    assert queued == [] and settlers == [True]
    assert sent == [
        ("unix://", THREAD, "turn-2", "Memory is low.", codex_urgent.client_id([message]))
    ]
    assert held.state is steered.State.ACCEPTED and steered.handed(message)
    assert receipts.receipt(message).startswith("steer accepted ")


@pytest.mark.parametrize(
    ("on", "address", "turn", "outcome"),
    [
        (False, "unix://", "turn-2", steering.Steer.STEERED),
        (True, "", "turn-2", steering.Steer.STEERED),
        (True, "unix://", "", steering.Steer.STEERED),
        (True, "unix://", "turn-2", steering.Steer.NOT_SENT),
    ],
    ids=["switch off", "lemon on its own server", "idle thread", "steer refused"],
)
def test_urgent_mail_that_is_not_steered_is_queued(monkeypatch, on, address, turn, outcome):
    switch(monkeypatch, on)
    steering_answers(monkeypatch, outcome, address, turn)
    message = urgent_message()
    queued: list[str] = []
    settlers: list[bool] = []

    codex_urgent.deliver(
        THREAD, "Memory is low.", (message,), queued.append, lambda: settlers.append(True)
    )

    assert queued == ["Memory is low."] and list(steered.unsettled()) == []
    assert receipts.receipt(message).startswith("delivered ")


def test_an_unanswered_steer_is_held_instead_of_queued(monkeypatch):
    switch(monkeypatch, True)
    steering_answers(monkeypatch, steering.Steer.UNSURE)
    message = urgent_message()
    queued: list[str] = []

    outcome = codex_urgent.deliver(
        THREAD, "Memory is low.", (message,), queued.append, lambda: None
    )

    [held] = steered.unsettled()
    assert outcome is steering.Steer.UNSURE and queued == []
    assert (held.thread, held.turn, held.text, held.messages, held.state) == (
        THREAD,
        "turn-2",
        "Memory is low.",
        (message,),
        steered.State.SENT,
    )
    assert receipts.receipt(message) == receipts.STEER_UNSETTLED


def test_a_retry_of_the_same_messages_uses_the_same_client_id():
    assert codex_urgent.client_id(["b", "a"]) == codex_urgent.client_id(["a", "b"])
    assert codex_urgent.client_id(["a"]) != codex_urgent.client_id(["a", "b"])


def test_a_steer_is_recorded_before_it_is_sent(monkeypatch):
    switch(monkeypatch, True)
    steering_answers(monkeypatch)
    message = urgent_message()
    seen: list[tuple[steered.Unsettled, ...]] = []
    monkeypatch.setattr(
        steering,
        "steer",
        lambda *args: seen.append(tuple(steered.unsettled())) or steering.Steer.STEERED,
    )

    codex_urgent.deliver(THREAD, "Memory is low.", (message,), lambda text: None, lambda: None)

    [(record,)] = seen
    assert (record.turn, record.messages, record.state) == (
        "turn-2",
        (message,),
        steered.State.SENT,
    )


def test_a_steer_whose_record_cannot_be_written_is_not_sent(monkeypatch):
    switch(monkeypatch, True)
    sent = steering_answers(monkeypatch)
    message = urgent_message()

    def full(record):
        raise OSError("disk full")

    monkeypatch.setattr(steered, "hold", full)
    with pytest.raises(OSError):
        codex_urgent.deliver(THREAD, "Memory is low.", (message,), lambda text: None, lambda: None)

    assert sent == [] and not steered.handed(message) and list(steered.unsettled()) == []


def test_a_refused_steer_whose_queue_fails_leaves_its_message_to_be_delivered(monkeypatch):
    switch(monkeypatch, True)
    steering_answers(monkeypatch, steering.Steer.NOT_SENT)
    message = urgent_message()

    def fails(text):
        raise RuntimeError("codex queue exited 1")

    with pytest.raises(RuntimeError):
        codex_urgent.deliver(THREAD, "Memory is low.", (message,), fails, lambda: None)

    assert list(steered.unsettled()) == [] and not steered.handed(message)


def test_a_steer_cut_off_after_its_record_is_written_is_settled_from_it(monkeypatch):
    switch(monkeypatch, True)
    sent = steering_answers(monkeypatch)
    message = urgent_message()

    def cut_off(where, thread, turn):
        raise OSError("stopped")

    monkeypatch.setattr(steering, "steer", lambda *args: cut_off(*args[:3]))
    with pytest.raises(OSError):
        codex_urgent.deliver(THREAD, "Memory is low.", (message,), lambda text: None, lambda: None)
    monkeypatch.setattr(steering, "settle", lambda *args: steering.Settled.OUT)
    queued: list[tuple[str, str]] = []
    codex_urgent.settle(lambda thread, text: queued.append((thread, text)))

    assert sent == [] and queued == [(THREAD, "Memory is low.")] and steered.handed(message)
