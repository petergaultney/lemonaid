"""The scout host's loops check their sources a few at a time."""

import threading
import time

from lemonaid import slots


def _run(*targets) -> None:
    threads = [threading.Thread(target=target, daemon=True) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()


def test_only_as_many_loops_as_there_are_slots_check_at_once():
    turns = slots.Slots(2)
    lock, inside, most = threading.Lock(), 0, 0

    def check() -> None:
        nonlocal inside, most
        with turns:
            with lock:
                inside += 1
                most = max(most, inside)
            time.sleep(0.01)
            with lock:
                inside -= 1

    _run(*[check] * 8)

    assert most == 2


def test_a_loop_gives_its_slot_up_while_it_sleeps():
    turns = slots.Slots(1)
    other_checked = threading.Event()

    def sleeper() -> None:
        with turns, slots.yielded():
            assert other_checked.wait(3)

    def other() -> None:
        with turns:
            other_checked.set()

    _run(sleeper, other)


def test_a_stuck_check_does_not_stop_the_others():
    turns = slots.Slots(1, patience=0.05)
    with turns:
        checked: list[int] = []

        def check() -> None:
            with turns:
                with slots.yielded():
                    pass
                checked.append(1)

        _run(check)

    assert checked == [1]
    _run(lambda: turns.__enter__())  # the stuck loop's slot came back, and only that one
    assert not turns._free.acquire(blocking=False)


def test_giving_up_a_slot_outside_one_does_nothing():
    turns = slots.Slots(1)
    with slots.yielded():
        pass

    assert turns._free.acquire(blocking=False)
