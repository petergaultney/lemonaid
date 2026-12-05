import threading

from lemonaid.inbox import watcher_service


def test_detached_reads_what_the_watcher_last_recorded():
    assert watcher_service.detached() == frozenset()

    watcher_service._record_detached({"claude:a", "claude:b"})
    assert watcher_service.detached() == {"claude:a", "claude:b"}

    watcher_service._record_detached(set())
    assert watcher_service.detached() == frozenset()


def test_status_reader_reads_a_brief_again_once_it_changes(tmp_path):
    brief = tmp_path / "brief.md"
    brief.write_text("# T\n\nStatus: merge\n\n## Now\n")
    status = watcher_service._status_reader()
    assert status(brief) == "merge"

    brief.write_text("# T\n\nStatus: blocked\n\n## Now\n")
    assert status(brief) == "blocked"

    brief.unlink()
    assert status(brief) == ""


def test_service_runs_the_watcher_and_keeps_the_host_up_until_it_stops(monkeypatch):
    monkeypatch.setattr(watcher_service.redirects, "redirected", lambda: False)
    started, stopped = [], []
    monkeypatch.setattr(
        watcher_service.session_watcher, "start", lambda *args: started.append(args)
    )
    monkeypatch.setattr(
        watcher_service, "stop_unified_watcher", lambda: stopped.append(True) or True
    )

    service = watcher_service.service()

    assert len(started) == 1
    assert service.tick(threading.Event()) > 0  # the host never exits idle while it runs
    assert len(started) == 1
    assert not service.pending()
    service.join()
    assert stopped == [True]


def test_a_redirected_home_s_watcher_does_not_keep_the_host_up(monkeypatch):
    monkeypatch.setattr(watcher_service.session_watcher, "start", lambda *args: None)
    monkeypatch.setattr(watcher_service.redirects, "redirected", lambda: True)

    assert watcher_service.service().tick(threading.Event()) == 0


def test_service_restarts_the_watcher_on_the_new_settings_when_the_config_changes(
    monkeypatch, tmp_path
):
    path = tmp_path / "config.toml"
    path.write_text('[inbox]\nauto_read = ["^OLD$"]\n')
    monkeypatch.setenv("LEMONAID_CONFIG", str(path))
    started, stops = [], [False]
    monkeypatch.setattr(
        watcher_service.session_watcher,
        "start",
        lambda config, *args: started.append([p.pattern for p in config.inbox.auto_read]),
    )
    monkeypatch.setattr(watcher_service, "stop_unified_watcher", lambda: stops.pop(0))
    service = watcher_service.service()

    path.write_text('[inbox]\nauto_read = ["^NEW$"]\n')
    service.tick(threading.Event())  # the old watcher hasn't stopped yet
    stops.append(True)
    service.tick(threading.Event())
    service.tick(threading.Event())

    assert started == [["^OLD$"], ["^NEW$"]]


def test_ensuring_starts_the_host_before_each_read(monkeypatch):
    calls = []
    monkeypatch.setattr(watcher_service.scout_start, "ensure_host", lambda: calls.append("host"))

    load = watcher_service.ensuring(lambda: calls.append("read") or "grove")

    assert load() == "grove"
    assert load() == "grove"
    assert calls == ["host", "read", "host", "read"]


def test_service_runs_no_watcher_when_turned_off(monkeypatch):
    started = []
    monkeypatch.setenv(watcher_service.OFF, "1")
    monkeypatch.setattr(
        watcher_service.session_watcher, "start", lambda *args: started.append(args)
    )

    service = watcher_service.service()

    assert service.tick(threading.Event()) == 0  # the host may exit idle
    assert started == []
