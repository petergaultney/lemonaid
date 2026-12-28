import json
import os
import threading
import time

import pytest

from lemonaid import pr_states
from lemonaid.watch import (
    cursors,
    delivery,
    github_api,
    github_drops,
    github_failures,
    pr_activity,
    pr_events,
    pr_poller,
    roles,
    scout_pollers,
    subscriptions,
)


def test_a_settled_doc_reports_current_unanswered_threads_without_an_extra_delay(tmp_path):
    doc = tmp_path / "review.md"
    doc.write_text('{{authorId="human" author="Human">>question<<}}')
    os.utime(doc, (time.time() - 60, time.time() - 60))
    spec = subscriptions.Subscription("doc", (str(doc),), "Author (IndexElf)", quiet=20)
    sent = []

    def deliver(message):
        sent.append(message)
        return True

    poll = scout_pollers.open_poller(spec, tmp_path / "cursors", "", deliver, ())
    poll()
    assert len(sent) == 1 and "question" in sent[0]


def test_an_already_closed_pr_is_silent_and_stops_being_polled(tmp_path, monkeypatch):
    snapshot = pr_activity.Snapshot("a" * 40, "MERGED", False, "", [], "main", "MERGEABLE", [])
    fetched, sent = [], []

    def fetch(*args, **kwargs):
        fetched.append(args)
        return snapshot

    monkeypatch.setattr(pr_activity, "fetch", fetch)
    spec = subscriptions.Subscription("pr", ("owner/repo", "12"), comments=True, ci=True)
    poll = scout_pollers.open_poller(spec, tmp_path / "cursors", "", sent.append, ())
    poll()
    poll()
    assert len(fetched) == 1
    assert sent == []


def test_a_closed_pr_is_still_read_and_its_recorded_state_follows_a_reopen(tmp_path, monkeypatch):
    states = iter(["CLOSED", "OPEN"])

    def fetch(*args, **kwargs):
        return pr_activity.Snapshot("a" * 40, next(states), False, "", [], "main", "MERGEABLE", [])

    monkeypatch.setattr(pr_activity, "fetch", fetch)
    spec = subscriptions.Subscription("pr", ("owner/repo", "12"), comments=True, ci=True)
    poll = scout_pollers.open_poller(spec, tmp_path / "cursors", "", lambda message: True, ())
    poll()
    assert pr_states.is_finished("owner/repo", "12")
    poll()
    assert not pr_states.is_finished("owner/repo", "12")


def test_an_outage_is_told_once_per_lemon_and_again_after_recovery(tmp_path):
    sent = []

    def fail(number):
        failure = tmp_path / "failures" / f"{number}.json"
        github_failures.failed(tmp_path, failure, f"o/r#{number}", sent.append, 60, 0)

    fail("12")
    fail("13")
    assert len(sent) == 1 and "Cannot reach GitHub for o/r#12" in sent[0]
    outage = json.loads((tmp_path / "failures" / "github-outage.json").read_text())
    assert outage["delivered"] and {"since", "awake_since"} <= outage.keys()

    github_failures.recovered(tmp_path, tmp_path / "failures" / "13.json", sent.append)
    assert len(sent) == 2 and "GitHub is reachable again" in sent[1]
    fail("12")
    assert len(sent) == 3


def _drop(ago):
    drop = {"dropped": time.time() - ago, "dropped_awake": time.monotonic() - ago}
    cursors.write_json(github_drops._path(), drop)


def test_a_flapping_connection_is_one_outage_until_it_holds(tmp_path, monkeypatch):
    # The monotonic clock starts at boot, which can be under half an hour ago on a CI host.
    monkeypatch.setattr(github_failures, "_CALM", 0.05)
    failure = tmp_path / "failures" / "12.json"
    sent = []
    for _ in range(5):
        github_failures.failed(tmp_path, failure, "o/r#12", sent.append, 60, 0)
        _drop(0)
        github_failures.recovered(tmp_path, failure, sent.append)
    assert len(sent) == 1

    time.sleep(0.06)
    github_failures.recovered(tmp_path, failure, sent.append)
    github_failures.recovered(tmp_path, failure, sent.append)
    assert len(sent) == 2 and "with no dropped connection since" in sent[1]


def test_an_undelivered_recovery_notice_is_sent_again(tmp_path):
    failure = tmp_path / "failures" / "12.json"
    sent = []

    def refuse(message):
        raise delivery.Failed("gone")

    github_failures.failed(tmp_path, failure, "o/r#12", sent.append, 60, 0)
    with pytest.raises(delivery.Failed):
        github_failures.recovered(tmp_path, failure, refuse)
    github_failures.recovered(tmp_path, failure, sent.append)
    assert len(sent) == 2 and "reachable again" in sent[1]


@pytest.mark.parametrize(
    ("role", "wake", "told"),
    [
        (roles.AUTHOR, None, 1),
        (roles.MENTION, None, 0),
        (roles.AUTHOR, ["comments"], 1),
        (roles.AUTHOR, ["state"], 0),
        (roles.AUTHOR, [], 0),
    ],
)
def test_a_pr_that_wakes_its_lemon_only_for_its_end_reports_no_outage(
    tmp_path, monkeypatch, role, wake, told
):
    config = tmp_path / "config.toml"
    override = f"[watch.roles.{role}]\nwake = {json.dumps(wake)}\n" if wake is not None else ""
    config.write_text(f"[watch]\ngithub_debounce = 0\n{override}")
    monkeypatch.setenv("LEMONAID_CONFIG", str(config))
    monkeypatch.setattr(pr_activity, "fetch", lambda *args, **kwargs: None)
    spec = subscriptions.Subscription("pr", ("o/r", "12"), role=role)
    sent = []
    scout_pollers.open_poller(spec, tmp_path / "cursors", "", sent.append, ())()
    assert len(sent) == told


def test_a_sleep_during_a_delivery_neither_repeats_the_notice_nor_loses_the_recovery(
    tmp_path, monkeypatch
):
    sent, clock = [], time.time
    other = tmp_path / "failures" / "13.json"

    def deliver(message):
        sent.append(message)
        monkeypatch.setattr(time, "time", lambda: clock() + 3600)
        github_failures.failed(tmp_path, other, "o/r#13", sent.append, 60, 0)
        github_failures.recovered(tmp_path, other, sent.append)

    github_failures.failed(tmp_path, tmp_path / "failures" / "12.json", "o/r#12", deliver, 60, 0)
    assert len(sent) == 1

    github_failures.recovered(tmp_path, other, sent.append)
    assert len(sent) == 2 and "reachable again" in sent[1]


def test_a_read_that_succeeds_before_the_debounce_ends_the_outage_unreported(tmp_path):
    record = tmp_path / "failures" / "github-outage.json"
    failure = tmp_path / "failures" / "12.json"
    sent = []

    github_failures.failed(tmp_path, failure, "o/r#12", sent.append, 60, 600)
    first = json.loads(record.read_text())["id"]
    github_failures.recovered(tmp_path, failure, sent.append)
    assert not record.exists()

    github_failures.failed(tmp_path, failure, "o/r#12", sent.append, 60, 600)
    assert sent == [] and json.loads(record.read_text())["id"] != first


def test_a_long_pause_is_reported_at_the_debounce_not_after_it(tmp_path):
    github_api._pause(github_api.Pause(time.time() + 3600, "quota"))
    failure = tmp_path / "failures" / "12.json"
    sent = []

    assert github_failures.failed(
        tmp_path, failure, "o/r#12", sent.append, 60, 600
    ) == pytest.approx(600)
    assert sent == []

    # A debounce of 0 stands for one that has run out, so the notice is sent and the wait
    # runs to the pause's end.
    assert 3590 < github_failures.failed(tmp_path, failure, "o/r#12", sent.append, 60, 0) <= 3600
    assert len(sent) == 1 and "quota is used up" in sent[0]


def test_an_outage_an_older_lemonaid_reported_stays_reported(tmp_path):
    record = tmp_path / "failures" / "github-outage.json"
    cursors.write_json(record, {"id": "a", "since": time.time() - 3600, "delivered": True})
    sent = []

    assert github_failures.failed(tmp_path, tmp_path / "f.json", "o/r#12", sent.append, 60, 600)
    assert sent == []


def test_a_read_that_succeeds_while_the_notice_is_delivered_does_not_lose_the_recovery(tmp_path):
    sent = []
    other = tmp_path / "failures" / "13.json"

    def deliver(message):
        sent.append(message)
        github_failures.recovered(tmp_path, other, sent.append)

    github_failures.failed(tmp_path, tmp_path / "failures" / "12.json", "o/r#12", deliver, 60, 0)
    assert len(sent) == 1

    github_failures.recovered(tmp_path, other, sent.append)
    assert len(sent) == 2 and "reachable again" in sent[1]


def test_an_outage_shorter_than_the_debounce_wakes_nobody(tmp_path, monkeypatch):
    monkeypatch.setattr(github_failures, "_retry_delay", lambda attempts, interval: 0)
    snapshot = pr_activity.Snapshot("b" * 40, "OPEN", False, "", [], "main", "MERGEABLE", [])
    state = [None]
    monkeypatch.setattr(pr_activity, "fetch", lambda *args, **kwargs: state[0])
    spec = subscriptions.Subscription("pr", ("o/r", "12"), comments=True)
    sent = []
    poll = scout_pollers.open_poller(spec, tmp_path, "", sent.append, ())
    for _ in range(5):
        poll()
    state[0] = snapshot
    poll()
    assert sent == []
    assert not (tmp_path / "failures" / "github-outage.json").exists()


def test_a_body_event_names_the_quiet_period_enforced_by_its_scout(tmp_path):
    doc = tmp_path / "review.md"
    doc.write_text("Before\n")
    spec = subscriptions.Subscription("doc", (str(doc),), edits=True, quiet=20)
    root = tmp_path / "cursors"
    scout_pollers.open_poller(spec, root, "", lambda message: True, ())
    doc.write_text("After\n")
    os.utime(doc, (time.time() - 60, time.time() - 60))
    sent = []
    poll = scout_pollers.open_poller(
        spec, root, "", lambda message: sent.append(message) or True, ()
    )
    poll()
    assert len(sent) == 1 and "quiet for 20s" in sent[0]


def test_a_comment_is_reported_at_the_settle_and_the_body_edit_after_the_quiet_period(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(scout_pollers, "_THREAD_SETTLE", 0.05)
    doc = tmp_path / "review.md"
    doc.write_text("Body\n")
    os.utime(doc, (time.time() - 60, time.time() - 60))
    spec = subscriptions.Subscription(
        "doc", (str(doc),), "Author (IndexElf)", edits=True, quiet=0.3
    )
    sent = []
    poll = scout_pollers.open_poller(
        spec, tmp_path / "cursors", "", lambda message: sent.append(message) or True, ()
    )
    poll()
    doc.write_text('Body\n{{authorId="human" author="Human">>question<<}}\nmore body\n')
    poll()
    assert sent == []  # the file just changed

    time.sleep(0.1)
    poll()
    assert len(sent) == 1 and "question" in sent[0] and "body of" not in sent[0]

    time.sleep(0.3)
    poll()
    poll()
    assert len(sent) == 2 and "body of" in sent[1]


def test_a_comment_settled_since_its_last_write_is_reported_though_it_changed_since_the_last_read(
    tmp_path,
):
    doc = tmp_path / "review.md"
    doc.write_text("Body\n")
    os.utime(doc, (time.time() - 60, time.time() - 60))
    spec = subscriptions.Subscription("doc", (str(doc),), "Author (IndexElf)", quiet=20)
    sent = []
    poll = scout_pollers.open_poller(
        spec, tmp_path / "cursors", "", lambda message: sent.append(message) or True, ()
    )
    poll()
    doc.write_text('Body\n{{authorId="human" author="Human">>question<<}}\n')
    os.utime(doc, (time.time() - 5, time.time() - 5))  # written between reads, settled since

    poll()

    assert len(sent) == 1 and "question" in sent[0]


def test_a_future_dated_doc_reports_its_comment_once_it_is_seen_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(scout_pollers, "_THREAD_SETTLE", 0.1)
    doc = tmp_path / "review.md"
    doc.write_text('{{authorId="human" author="Human">>question<<}}')
    os.utime(doc, (time.time() + 3600, time.time() + 3600))
    spec = subscriptions.Subscription("doc", (str(doc),), "Author (IndexElf)", quiet=20)
    sent = []
    poll = scout_pollers.open_poller(
        spec, tmp_path / "cursors", "", lambda message: sent.append(message) or True, ()
    )
    poll()
    assert sent == []

    time.sleep(0.15)
    poll()
    assert len(sent) == 1 and "question" in sent[0]


def test_a_change_that_keeps_an_old_mtime_waits_out_the_settle(tmp_path, monkeypatch):
    monkeypatch.setattr(scout_pollers, "_THREAD_SETTLE", 0.1)
    doc = tmp_path / "review.md"
    doc.write_text("Before\n")
    old = time.time() - 60
    os.utime(doc, (old, old))
    spec = subscriptions.Subscription("doc", (str(doc),), "Author (IndexElf)", quiet=20)
    sent = []
    poll = scout_pollers.open_poller(
        spec, tmp_path / "cursors", "", lambda message: sent.append(message) or True, ()
    )
    poll()
    doc.write_text('Before\n{{authorId="human" author="Human">>question<<}}\n')
    os.utime(doc, (old, old))
    poll()
    assert sent == []

    time.sleep(0.15)
    poll()
    assert len(sent) == 1 and "question" in sent[0]


def test_a_failed_read_waits_longer_each_time_before_the_next(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(pr_activity, "fetch", lambda *args, **kwargs: fetched.append(1))
    delays = []

    def delay(attempts, interval):
        delays.append(attempts)
        return 0 if attempts < 2 else 3600

    monkeypatch.setattr(github_failures, "_retry_delay", delay)
    spec = subscriptions.Subscription("pr", ("o/r", "12"))
    poll = scout_pollers.open_poller(spec, tmp_path, "", lambda message: True, ())
    for _ in range(4):
        poll()
    assert len(fetched) == 2
    assert delays == [1, 2]


def test_a_quota_pause_is_told_once_per_lemon_and_never_as_unreachable(tmp_path, monkeypatch):
    monkeypatch.setattr(github_api, "_JITTER", 0)
    github_api._pause(github_api.Pause(time.time() + 3600, "quota"))
    sent = []
    for number in ("12", "13"):
        for _ in range(3):
            failure = tmp_path / "failures" / f"{number}.json"
            github_failures.failed(tmp_path, failure, f"o/r#{number}", sent.append, 60, 0)
    assert len(sent) == 1
    assert "quota is used up until" in sent[0]


def test_concurrent_scouts_tell_a_lemon_about_one_pause_once(tmp_path, monkeypatch):
    monkeypatch.setattr(github_api, "_JITTER", 0)
    github_api._pause(github_api.Pause(time.time() + 3600, "quota"))
    sent, second = [], threading.Event()

    def deliver(message):
        sent.append(message)
        second.wait(0.5)  # a second scout may try to deliver while this one waits
        return True

    def scout(number):
        failure = tmp_path / "failures" / f"{number}.json"
        if number == "13":
            second.set()
        github_failures.failed(tmp_path, failure, f"o/r#{number}", deliver, 60, 0)

    threads = [threading.Thread(target=scout, args=(n,)) for n in ("12", "13")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(sent) == 1


def test_a_read_that_succeeds_during_a_pause_keeps_the_pause_notice(tmp_path, monkeypatch):
    monkeypatch.setattr(github_api, "_JITTER", 0)
    github_api._pause(github_api.Pause(time.time() + 3600, "quota"))
    sent = []
    github_failures.failed(
        tmp_path, tmp_path / "failures" / "12.json", "o/r#12", sent.append, 60, 0
    )
    github_failures.recovered(tmp_path, tmp_path / "failures" / "13.json", sent.append)
    github_failures.failed(
        tmp_path, tmp_path / "failures" / "14.json", "o/r#14", sent.append, 60, 0
    )
    assert len(sent) == 1


def test_a_command_poller_reports_an_exit_once(tmp_path):
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-c", "pass"])
    spec = subscriptions.Subscription("command", ("999999",))
    sent = []
    poll = scout_pollers.open_poller(spec, tmp_path / "cursors" / "x.Lemon", "", sent.append, ())
    poll()
    poll()
    assert done.returncode == 0
    assert len(sent) == 1 and "process 999999 is not running" in sent[0]


def test_a_pr_the_live_poller_cannot_read_reaches_the_outage_path_and_recovers(
    tmp_path, monkeypatch
):
    repository = {"pullRequest": {"state": "OPEN"}}
    reads, failures, recoveries = [], [], []
    monkeypatch.setattr(pr_activity, "read", lambda *key: reads.append(key))
    monkeypatch.setattr(github_failures, "failed", lambda *args, **kw: failures.append(args) or 0)
    monkeypatch.setattr(github_failures, "recovered", lambda *args: recoveries.append(args))
    snap = pr_activity.Snapshot("a" * 40, "OPEN", False, "", [], "main", "MERGEABLE", [])
    monkeypatch.setattr(
        pr_activity,
        "fetch",
        lambda repo, number, *args, source, **kw: source(repo, number) and snap,
    )
    spec = subscriptions.Subscription("pr", ("owner/repo", "12"), comments=True, ci=True)
    poll = scout_pollers.open_poller(spec, tmp_path / "cursors", "", lambda message: True, ())
    pr_poller._beat()
    path = pr_poller._snapshot_path("owner/repo", 12)
    cursors.write_json(path, {"fingerprint": "", "fetched": 0, "repository": repository})
    old = time.time() - pr_poller._BEHIND - 1
    os.utime(path, (old, old))

    poll()
    assert len(failures) == 1 and not recoveries

    os.utime(path)
    monkeypatch.setattr(pr_events, "poll", lambda *args, **kwargs: None)
    poll()
    assert len(recoveries) == 1
    assert reads == []


def _mention_poller(tmp_path, monkeypatch, states, sent, fetched):
    def fetch(*args, **kwargs):
        fetched.append(args)
        return pr_activity.Snapshot("a" * 40, next(states), False, "", [], "main", "MERGEABLE", [])

    monkeypatch.setattr(pr_activity, "fetch", fetch)
    spec = subscriptions.Subscription(
        "pr", ("owner/repo", "12"), role=roles.MENTION, mentioned=True
    )
    return scout_pollers.open_poller(spec, tmp_path / "cursors", "", sent.append, ())


def test_a_linked_pr_that_closes_asks_once_whether_the_link_still_matters(tmp_path, monkeypatch):
    sent, fetched = [], []
    poll = _mention_poller(tmp_path, monkeypatch, iter(["OPEN", "CLOSED"]), sent, fetched)
    poll()
    poll()
    poll()

    assert len(fetched) == 2
    [message] = sent
    assert message.startswith("PR #12 is now CLOSED, and your brief still links to it")


def test_a_pr_linked_after_it_merged_is_not_read_or_asked_about(tmp_path, monkeypatch):
    pr_states.record("owner/repo", "12", "MERGED")
    sent, fetched = [], []
    _mention_poller(tmp_path, monkeypatch, iter(["MERGED"]), sent, fetched)()

    assert fetched == sent == []


def test_a_pr_this_lemon_saw_close_is_not_read_again_by_a_new_scout(tmp_path, monkeypatch):
    sent, fetched = [], []
    _mention_poller(tmp_path, monkeypatch, iter(["OPEN", "MERGED"]), sent, fetched)()
    poll = _mention_poller(tmp_path, monkeypatch, iter(["MERGED"]), sent, fetched)
    poll()
    _mention_poller(tmp_path, monkeypatch, iter([]), sent, fetched)()

    assert len(fetched) == 2
    [message] = sent
    assert message.startswith("PR #12 is now MERGED, and your brief still links to it")
