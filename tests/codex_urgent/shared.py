import typing as ty

import pytest

from lemonaid.codex_config import CodexConfig
from lemonaid.config import Config
from lemonaid.harness.codex import steering
from lemonaid.messages import codex_urgent, receipts, store

THREAD = "thread-1"


def urgent_message() -> str:
    """The ID of an urgent message already taken from its mailbox, as a scout takes it."""
    mailbox = store.mailbox_for_id("Work.alpha")
    path = store.send(mailbox, "Memory is low.", "claude:sender", urgent=True)
    store.mark_done(path)
    return receipts.message_id(path)


def switch(monkeypatch: pytest.MonkeyPatch, on: bool) -> None:
    monkeypatch.setattr(
        codex_urgent, "load_config", lambda: Config(codex=CodexConfig(steer_urgent_mail=on))
    )


def steering_answers(
    monkeypatch: pytest.MonkeyPatch,
    outcome: steering.Steer = steering.Steer.STEERED,
    address: str = "unix://",
    turn: str = "turn-2",
) -> list[tuple[ty.Any, ...]]:
    """The steers sent into *turn*, the thread's running turn, each answered with *outcome*."""
    sent: list[tuple[ty.Any, ...]] = []

    def steer(where, thread, expected, text, client):
        sent.append((where, thread, expected, text, client))
        return outcome

    monkeypatch.setattr(steering, "address", lambda thread: address)
    monkeypatch.setattr(steering, "running_turn", lambda where, thread: turn)
    monkeypatch.setattr(steering, "steer", steer)
    return sent
