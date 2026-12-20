import queue

from lemonaid.watch import briefs_events, notes, scouts, subscriptions

from ..watch_briefs.shared import lemon, link


def test_timer_finds_a_new_child_without_building_an_event_watch_list(tmp_path, monkeypatch):
    parent, _ = lemon("parent")
    listings = []
    monkeypatch.setattr(briefs_events, "brief_paths", lambda *args: listings.append(1) or [])
    output = queue.Queue()
    spec = subscriptions.Subscription("briefs", (parent,), interval=0.02, quiet=0)
    scout = scouts.Scout(spec, tmp_path / "cursors", "", output, (), notes.none)
    scout.thread.start()
    try:
        assert scout.ready.wait(2)
        child, _ = lemon("child", state="done", channel="codex:child")
        link(child, parent)
        pending = output.get(timeout=3)
        assert child in pending.message
        assert not listings
        pending.delivered = True
        pending.acknowledged.set()
    finally:
        scout.stop()
        scout.thread.join(2)
