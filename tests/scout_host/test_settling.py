"""How often a detector polls around a change, and after it starts."""

import os
import queue
import threading
import time

from lemonaid.watch import notes, scout_pollers, scouts, subscriptions, waits


class _NoEvents:
    """Pacing whose events never arrive, as when one is missed."""

    idle = 0.8
    slots = waits.TIMERS.slots

    def watch(self, paths, pids, wake: threading.Event, contents=()):
        return lambda: None

    def wake_all(self) -> None:
        pass


def test_a_change_found_without_an_event_is_delivered_after_its_quiet_period(tmp_path, monkeypatch):
    watched = tmp_path / "watched.md"
    watched.write_text("before")
    monkeypatch.setattr(scouts, "_SETTLE", 0.02)
    output: queue.Queue[scouts.Pending] = queue.Queue()
    spec = subscriptions.Subscription("file", (str(watched),), interval=0.01, quiet=0.1)
    scout = scouts.Scout(spec, tmp_path / "cursors", "", output, (), notes.none, _NoEvents())
    scout.thread.start()
    try:
        assert scout.ready.wait(1)
        time.sleep(0.3)  # past the startup window, so the scout sleeps its idle interval
        start = time.monotonic()
        watched.write_text("after")

        pending = output.get(timeout=3)

        assert time.monotonic() - start < _NoEvents.idle + spec.quiet + 0.3
        pending.delivered = True
        pending.acknowledged.set()
    finally:
        scout.stop()
        scout.thread.join(2)


def _aged(path, text: str) -> None:
    path.write_text(text)
    os.utime(path, (time.time() - 3600, time.time() - 3600))


def test_a_change_made_while_the_host_was_down_is_delivered_after_the_quiet_period(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(_NoEvents, "idle", 30.0)
    watched = tmp_path / "watched.md"
    _aged(watched, "before")
    output: queue.Queue[scouts.Pending] = queue.Queue()
    spec = subscriptions.Subscription("file", (str(watched),), interval=0.01, quiet=0.1)

    def scout() -> scouts.Scout:
        started = scouts.Scout(spec, tmp_path / "cursors", "", output, (), notes.none, _NoEvents())
        started.thread.start()
        assert started.ready.wait(1)
        return started

    first = scout()
    first.stop()
    first.thread.join(2)
    _aged(watched, "after")
    second = scout()
    try:
        pending = output.get(timeout=2)
        pending.delivered = True
        pending.acknowledged.set()
    finally:
        second.stop()
        second.thread.join(2)


def test_a_detector_whose_source_is_old_polls_twice_and_then_sleeps(tmp_path, monkeypatch):
    monkeypatch.setattr(_NoEvents, "idle", 30.0)
    polls: list[float] = []
    monkeypatch.setattr(
        scout_pollers, "open_poller", lambda *args: lambda: polls.append(time.monotonic())
    )
    watched = tmp_path / "watched.md"
    _aged(watched, "before")
    spec = subscriptions.Subscription("doc", (str(watched),), interval=0.01, quiet=0.2)
    scout = scouts.Scout(spec, tmp_path / "cursors", "", queue.Queue(), (), notes.none, _NoEvents())
    scout.thread.start()
    time.sleep(0.8)
    scout.stop()
    scout.thread.join(2)

    assert len(polls) == 2 and polls[1] - polls[0] >= spec.quiet


def test_a_detector_that_crashes_as_it_starts_is_ready_and_starts_again(tmp_path, monkeypatch):
    monkeypatch.setattr(scouts, "_RETRY_SECONDS", 0.05)
    pacing, opened = _NoEvents(), threading.Event()
    registrations: list[int] = []

    def watch(*args):
        registrations.append(1)
        if len(registrations) == 1:
            raise OSError("too many open files")

        return lambda: None

    monkeypatch.setattr(pacing, "watch", watch)
    monkeypatch.setattr(scout_pollers, "open_poller", lambda *args: opened.set)
    watched = tmp_path / "watched.md"
    watched.write_text("text")
    detected = threading.Event()
    spec = subscriptions.Subscription("doc", (str(watched),))
    scout = scouts.Scout(
        spec, tmp_path / "cursors", "", queue.Queue(), (), notes.none, pacing, detected
    )
    scout.thread.start()
    try:
        assert scout.ready.wait(1) and detected.is_set()
        assert opened.wait(1)
    finally:
        scout.stop()
        scout.thread.join(2)


def test_a_deadline_soon_after_the_start_is_reported_on_time(tmp_path, monkeypatch):
    monkeypatch.setattr(_NoEvents, "idle", 30.0)
    watched = tmp_path / "watched.md"
    _aged(watched, "before")
    output: queue.Queue[scouts.Pending] = queue.Queue()
    spec = subscriptions.Subscription(
        "file", (str(watched),), interval=0.01, quiet=0.05, deadline="1s"
    )
    scout = scouts.Scout(spec, tmp_path / "cursors", "", output, (), notes.none, _NoEvents())
    scout.thread.start()
    try:
        pending = output.get(timeout=3)
        assert "by deadline" in pending.label
        pending.delivered = True
        pending.acknowledged.set()
    finally:
        scout.stop()
        scout.thread.join(2)
