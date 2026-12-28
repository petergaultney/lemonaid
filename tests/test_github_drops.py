import contextlib
import subprocess
import threading

import pytest

from lemonaid.watch import github_api, github_drops
from lemonaid.watch.github_drops import Drop


def _replay(events):
    """The record after `(seconds, query, answered)` events."""
    saved = {}
    for at, query, ok in events:
        after = github_drops._after_answer if ok else github_drops._after_failure
        saved = after(saved, query, Drop(at, at))
    return saved


def test_only_a_second_failure_soon_after_another_is_a_drop():
    window = github_drops._WINDOW
    assert "dropped" not in _replay([(1000, "a", False)])
    assert "dropped" not in _replay([(1000, "a", False), (1000 + window, "a", False)])
    assert _replay([(1000, "a", False), (1030, "a", False)])["dropped"] == 1030


@pytest.mark.parametrize("healthy_every", [60, 600])
def test_a_query_that_always_fails_beside_a_healthy_one_stops_counting(healthy_every):
    broken_from_the_start = sorted(
        [
            *((t, "ok", True) for t in range(0, 7200, healthy_every)),
            *((t, "bad", False) for t in range(1, 7200, 60)),
        ]
    )
    assert "dropped" not in _replay(broken_from_the_start)

    later = _replay([(0, "bad", True), *broken_from_the_start])
    assert later["dropped"] <= github_drops._KNOWN_GOOD


def test_a_machine_with_one_query_drops_however_long_it_fails():
    failing = [(t, "only", False) for t in range(60, 14400, 60)]
    assert _replay([(0, "only", True), *failing])["dropped"] == failing[-1][0]


def test_queries_answered_now_and_then_keep_dropping():
    lossy = [(t, q, (t // 60 + i) % 3 == 0) for t in range(0, 7200, 60) for i, q in enumerate("ab")]
    assert _replay(lossy)["dropped"] >= 7000


def test_failures_at_the_same_moment_are_both_counted(monkeypatch):
    saved, both = github_drops._saved, threading.Barrier(2)

    def slow_saved():
        found = saved()
        with contextlib.suppress(threading.BrokenBarrierError):
            both.wait(0.2)  # without a lock, both read the empty record here
        return found

    monkeypatch.setattr(github_drops, "_saved", slow_saved)
    threads = [threading.Thread(target=github_drops.failed, args=([q],)) for q in "ab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert "dropped" in saved()


def test_calm_counts_from_the_drop_and_a_restart_forgets_it():
    assert github_drops.calm(Drop(1000, 10), 70) == 60
    assert github_drops.calm(Drop(1000, 10), 5) == float("inf")
    assert github_drops.calm(None, 5) == float("inf")


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "dropped"),
    [
        (1, "", "error connecting to api.github.com", True),
        (1, "HTTP/2.0 502 Bad Gateway\n\n<html>", "gh: HTTP 502", True),
        (1, "", "gh: Not Found (HTTP 404)", False),
        (1, 'HTTP/2.0 200 OK\n\n{"errors": []}', "gh: Could not resolve", False),
        (0, 'HTTP/2.0 200 OK\n\n{"data": {}}', "", False),
    ],
)
def test_only_calls_github_could_not_serve_count(monkeypatch, returncode, stdout, stderr, dropped):
    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, returncode, stdout, stderr)

    monkeypatch.setattr(github_api.subprocess, "run", run)
    for _ in range(2):
        github_api.graphql([], "{}")
    assert (github_drops.latest() is not None) == dropped
