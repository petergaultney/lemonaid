import queue

from lemonaid import pr_states
from lemonaid.watch import notes, pr_detector, roles, scouts, subscriptions


def test_old_mention_releases_its_detector_and_signals_ready(tmp_path, monkeypatch):
    pr_states.record("owner/repo", "12", "MERGED")
    loads = []
    monkeypatch.setattr(pr_detector, "load_config", lambda: loads.append(1))
    spec = subscriptions.Subscription("pr", ("owner/repo", "12"), role=roles.MENTION)
    scout = scouts.Scout(spec, tmp_path, "", queue.Queue(), (), notes.none)
    scout.thread.start()
    try:
        scout.thread.join(2)
        assert not scout.thread.is_alive()
        assert scout.ready.is_set() and scout.output.empty()
        assert not loads
    finally:
        scout.stop()
