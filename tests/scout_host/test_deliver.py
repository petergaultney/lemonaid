import functools
import queue
import threading

from lemonaid.watch import delivery, notes, scouts, subscriptions


class _TimesOut(threading.Event):
    """An acknowledgement whose waits all time out, as when one is set just after the wait gave up."""

    def wait(self, timeout: float | None = None) -> bool:
        super().wait(timeout)
        return False


def _scout(tmp_path, output: "queue.Queue[scouts.Pending]") -> scouts.Scout:
    spec = subscriptions.Subscription("file", (str(tmp_path / "watched"),))
    return scouts.Scout(spec, tmp_path / "cursors", "", output, (), notes.none)


def _deliver(scout: scouts.Scout, results: list) -> threading.Thread:
    def run() -> None:
        try:
            results.append(scout.deliver("changed"))
        except delivery.Failed as error:
            results.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def test_a_batch_delivered_just_before_its_scouts_stop_counts_as_delivered(tmp_path, monkeypatch):
    monkeypatch.setattr(
        scouts, "Pending", functools.partial(scouts.Pending, acknowledged=_TimesOut())
    )
    output: queue.Queue[scouts.Pending] = queue.Queue()
    scout, results = _scout(tmp_path, output), []
    thread = _deliver(scout, results)
    pending = output.get(timeout=5)
    pending.delivered = True
    pending.acknowledged.set()
    scout.stop()
    thread.join(5)
    assert results == [True]


def test_a_batch_its_scout_stopped_before_delivering_is_not_delivered(tmp_path):
    output: queue.Queue[scouts.Pending] = queue.Queue()
    scout, results = _scout(tmp_path, output), []
    thread = _deliver(scout, results)
    output.get(timeout=5)
    scout.stop()
    thread.join(5)
    assert len(results) == 1 and isinstance(results[0], delivery.Failed)
