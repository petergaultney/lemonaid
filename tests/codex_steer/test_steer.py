import pytest

from lemonaid.messages import codex_steer

from .shared import THREAD, steering_answers


def test_mail_for_a_running_turn_is_steered_into_it(monkeypatch):
    sent = steering_answers(monkeypatch)
    queued: list[str] = []

    steered = codex_steer.steer(THREAD, "Memory is low.", queued.append)

    [(where, thread, turn, text, client)] = sent
    assert queued == [] and (where, thread, turn, text) == (
        "unix://",
        THREAD,
        "turn-2",
        "Memory is low.",
    )
    assert steered == codex_steer.Steered("unix://", THREAD, "turn-2", client, "Memory is low.")


@pytest.mark.parametrize(
    ("address", "turn", "sent_ok"),
    [("", "turn-2", True), ("unix://", "", True), ("unix://", "turn-2", False)],
    ids=["lemon on its own server", "idle thread", "steer refused"],
)
def test_mail_that_is_not_steered_is_queued(monkeypatch, address, turn, sent_ok):
    steering_answers(monkeypatch, sent_ok, address, turn)
    queued: list[str] = []

    assert codex_steer.steer(THREAD, "Memory is low.", queued.append) is None
    assert queued == ["Memory is low."]


def test_each_steer_has_its_own_client_id(monkeypatch):
    sent = steering_answers(monkeypatch)

    codex_steer.steer(THREAD, "Memory is low.", lambda text: None)
    codex_steer.steer(THREAD, "Memory is low.", lambda text: None)

    assert len({client for *_, client in sent}) == 2
