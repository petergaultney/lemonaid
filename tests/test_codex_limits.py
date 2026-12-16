"""Codex's rate limits come from the service's kept answer, so polling them starts no Codex."""

import os
import threading
import time

import pytest

from lemonaid.harness.codex import app_server, limits, service, snapshot
from lemonaid.watch import scout_start

_WINDOW = limits.Window("primary", 60, 9, 10080)


class _Codex:
    """An app-server that answers each question with *reply*, or with None never answers."""

    def __init__(self, reply: dict | None) -> None:
        self.reply = reply
        self.asked: list[str] = []
        self.closed = False

    def ask(self, calls, timeout):
        self.asked += [method for method, _ in calls]
        if self.reply is None:
            raise app_server.NoAnswer("timed out")

        return [self.reply]

    def alive(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def _used(percent: float) -> dict:
    window = {"usedPercent": percent, "windowDurationMins": 10080, "resetsAt": 9}
    return {"result": {"rateLimits": {"primary": window, "secondary": None}}}


@pytest.fixture
def once(monkeypatch):
    """A short-lived Codex 60% through its window; the questions it was asked, and the hosts started."""
    codex = _Codex(_used(60))
    hosts: list[None] = []
    monkeypatch.setattr(
        app_server, "once", lambda question, about, unanswered, timeout: question(codex)
    )
    monkeypatch.setattr(scout_start, "ensure_host", lambda: hosts.append(None))
    return codex.asked, hosts


def _age(path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


def _tick(state: service._State) -> int:
    state.looked = 0.0
    work = service.tick(state, threading.Event())
    if state.worker is not None:
        state.worker.join()
    return work


def test_polling_asks_codex_once_and_starts_the_host(once):
    asked, hosts = once

    assert [limits.windows() for _ in range(3)] == [[_WINDOW]] * 3
    assert asked == ["account/rateLimits/read"]
    assert hosts == [None]


def test_limits_the_service_stopped_reading_are_asked_again(once):
    asked, _ = once
    limits.windows()
    for path in (limits._path(), snapshot.root() / "limits-turn"):
        _age(path, snapshot.STALE + 1)

    assert limits.windows() == [_WINDOW]
    assert len(asked) == 2


def test_the_service_reads_them_only_while_someone_asks(monkeypatch, once):
    codex = _Codex(_used(75))
    monkeypatch.setattr(app_server, "start", lambda timeout: codex)
    state = service._State()
    assert _tick(state) == 0
    assert codex.asked == []

    limits.windows()
    assert _tick(state) == 1
    assert limits.windows() == [_WINDOW._replace(used_percent=75)]

    _age(limits._asked_path(), service.KEEP_UP + 1)
    state.attempted = 0.0
    assert _tick(state) == 0
    assert codex.asked == ["account/rateLimits/read"]


def test_a_login_without_limits_is_not_asked_at_every_poll(monkeypatch, once):
    asked, _ = once
    monkeypatch.setattr(app_server, "start", lambda timeout: _Codex({"error": {"message": "no"}}))
    limits._asked_path().parent.mkdir(parents=True, exist_ok=True)
    limits._asked_path().touch()
    _tick(service._State())

    assert limits.windows() == []
    assert asked == []


def test_a_new_login_gets_a_new_server(monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    servers: list[_Codex] = []
    monkeypatch.setattr(
        app_server, "start", lambda timeout: servers.append(_Codex(_used(1))) or servers[-1]
    )
    state = service._State()
    service._refresh(state, set(), True)
    service._refresh(state, set(), True)
    assert len(servers) == 1

    (tmp_path / "auth.json").write_text("{}")
    service._refresh(state, set(), True)
    assert len(servers) == 2


def _serve(monkeypatch, *servers: _Codex | None) -> list[_Codex | None]:
    """Each start gets the next of *servers*, None for one that fails; those still unused."""
    left = list(servers)
    monkeypatch.setattr(app_server, "start", lambda timeout: left.pop(0))
    return left


@pytest.mark.parametrize("server", [None, _Codex(None)], ids=["won't start", "won't answer"])
def test_polling_a_codex_that_fails_starts_it_once(monkeypatch, server):
    left = _serve(monkeypatch, server, _Codex(_used(60)))
    monkeypatch.setattr(scout_start, "ensure_host", lambda: None)

    assert [limits.windows() for _ in range(3)] == [[]] * 3
    assert len(left) == 1

    _age(snapshot.root() / "limits-turn", snapshot.STALE + 1)
    assert limits.windows() == [_WINDOW]


def test_a_login_without_limits_still_starts_the_host(monkeypatch):
    hosts: list[None] = []
    _serve(monkeypatch, _Codex({"error": {"message": "no"}}))
    monkeypatch.setattr(scout_start, "ensure_host", lambda: hosts.append(None))

    assert limits.windows() == []
    assert hosts == [None]


def test_readers_at_the_same_time_share_one_start(monkeypatch):
    monkeypatch.setattr(scout_start, "ensure_host", lambda: None)
    starts: list[_Codex] = []

    def start(timeout):
        starts.append(_Codex(_used(60)))
        time.sleep(0.3)  # long enough for the other reader to find no answer too
        return starts[-1]

    monkeypatch.setattr(app_server, "start", start)
    answers: list[list[limits.Window]] = []
    readers = [threading.Thread(target=lambda: answers.append(limits.windows())) for _ in range(2)]
    for reader in readers:
        reader.start()
    for reader in readers:
        reader.join()

    assert answers == [[_WINDOW]] * 2
    assert len(starts) == 1


def _want_limits() -> None:
    limits._asked_path().parent.mkdir(parents=True, exist_ok=True)
    limits._asked_path().touch()


def test_the_service_waits_an_interval_to_start_codex_again(monkeypatch):
    left = _serve(monkeypatch, None, None)
    _want_limits()
    state = service._State()
    for _ in range(3):
        _tick(state)
    assert len(left) == 1

    state.attempted -= service.INTERVAL
    _tick(state)
    assert left == []


def test_a_server_that_stops_answering_about_limits_is_replaced_later(monkeypatch):
    silent = _Codex(None)
    left = _serve(monkeypatch, silent, _Codex(_used(75)))
    _want_limits()
    state = service._State()
    _tick(state)
    assert silent.closed

    state.attempted -= service.INTERVAL
    assert _tick(state) == 0
    assert len(left) == 1

    state.limits_failed -= snapshot.STALE
    _tick(state)
    assert limits.windows() == [_WINDOW._replace(used_percent=75)]


def test_threads_are_kept_when_the_limits_go_unanswered(monkeypatch):
    _serve(monkeypatch, _Codex(None))
    monkeypatch.setattr(
        service.stored, "read", lambda server, threads, timeout: dict.fromkeys(threads)
    )
    state = service._State()
    service._refresh(state, {"a"}, True)

    assert snapshot.read() == {"a": None}
    assert not state.unavailable
