import typing as ty

import pytest

from lemonaid.harness.codex import steering

THREAD = "thread-1"


def steering_answers(
    monkeypatch: pytest.MonkeyPatch,
    sent_ok: bool = True,
    address: str = "unix://",
    turn: str = "turn-2",
) -> list[tuple[ty.Any, ...]]:
    """The steers sent into *turn*, the thread's running turn, each answered *sent_ok*."""
    sent: list[tuple[ty.Any, ...]] = []

    def steer(where, thread, expected, text, client):
        sent.append((where, thread, expected, text, client))
        return sent_ok

    monkeypatch.setattr(steering, "address", lambda thread: address)
    monkeypatch.setattr(steering, "running_turn", lambda where, thread: turn)
    monkeypatch.setattr(steering, "steer", steer)
    return sent


def settles_as(monkeypatch: pytest.MonkeyPatch, *found: steering.Settled) -> None:
    """Each check finds the next of *found*, then the last again."""
    answers = iter(found)
    last = found[-1]
    monkeypatch.setattr(steering, "settle", lambda *args: next(answers, last))
