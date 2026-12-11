"""A unified waiter counts as armed only while it keeps polling."""

import os
import time

from lemonaid.messages import store, waiter
from lemonaid.watch import wait_state, waiter_lock

_LEMON = "task.IndexElf"


def _age(lemon_id: str, seconds: float) -> None:
    then = time.time() - seconds
    for path in wait_state.lock_path(lemon_id).parent.glob("wait.*"):
        os.utime(path, (then, then))


def test_a_waiter_that_stops_polling_is_deaf_until_it_beats_again():
    lock = wait_state.lock_path(_LEMON)
    lock.parent.mkdir(parents=True)
    mailbox = store.mailbox_for_id(_LEMON)
    with waiter_lock.acquire(lock), waiter.armed(mailbox):
        assert wait_state.is_armed(_LEMON) and not wait_state.deaf(_LEMON)

        _age(_LEMON, wait_state.STALE + 1)
        assert wait_state.deaf(_LEMON)
        assert not wait_state.is_armed(_LEMON)
        assert not waiter.is_armed(mailbox)

        wait_state.beat(_LEMON)
        assert wait_state.is_armed(_LEMON) and waiter.is_armed(mailbox)


def test_a_waiter_is_not_deaf_after_the_computer_sleeps_but_is_when_awake_and_silent(monkeypatch):
    lock = wait_state.lock_path(_LEMON)
    lock.parent.mkdir(parents=True)
    with waiter_lock.acquire(lock):
        wait_state.beat(_LEMON)
        slept = time.time() + 3600
        monkeypatch.setattr(wait_state.time, "time", lambda: slept)
        assert wait_state.is_armed(_LEMON) and not wait_state.deaf(_LEMON)

        awake = time.monotonic() + wait_state.STALE + 1
        monkeypatch.setattr(wait_state.time, "monotonic", lambda: awake)
        assert wait_state.deaf(_LEMON)


def test_a_waiter_that_stops_polling_is_deaf_although_the_wall_clock_went_back(monkeypatch):
    lock = wait_state.lock_path(_LEMON)
    lock.parent.mkdir(parents=True)
    with waiter_lock.acquire(lock):
        wait_state.beat(_LEMON)
        earlier = time.time() - 3600
        awake = time.monotonic() + wait_state.STALE + 1
        monkeypatch.setattr(wait_state.time, "time", lambda: earlier)
        monkeypatch.setattr(wait_state.time, "monotonic", lambda: awake)

        assert wait_state.deaf(_LEMON) and not wait_state.is_armed(_LEMON)


def test_a_waiter_that_beat_after_the_wall_clock_went_back_is_not_deaf_after_sleep(monkeypatch):
    lock = wait_state.lock_path(_LEMON)
    lock.parent.mkdir(parents=True)
    with waiter_lock.acquire(lock):
        taken = time.time() + 3600  # the clock went back an hour after the lock was taken
        os.utime(lock, (taken, taken))
        wait_state.beat(_LEMON)
        slept = time.time() + 7200
        monkeypatch.setattr(wait_state.time, "time", lambda: slept)

        assert wait_state.is_armed(_LEMON) and not wait_state.deaf(_LEMON)


def test_a_silent_lemon_with_no_waiter_is_not_deaf():
    lock = wait_state.lock_path(_LEMON)
    lock.parent.mkdir(parents=True)
    waiter_lock.acquire(lock).close()
    _age(_LEMON, wait_state.STALE + 1)

    assert not wait_state.deaf(_LEMON)
