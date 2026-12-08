import pytest

from lemonaid.harness.codex import steering


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([["/opt/codex --remote unix:// resume thread-1"]], "unix://"),
        ([["codex --remote=unix:///tmp/d.sock resume thread-1"]], "unix:///tmp/d.sock"),
        ([["codex --no-daemon resume thread-1"]], ""),
        ([["codex --remote unix:// resume thread-2"]], ""),
        ([["codex app-server daemon run thread-1"]], ""),
        ([["codex --remote ws://127.0.0.1:9 resume thread-1"]], ""),
    ],
    ids=[
        "default socket",
        "named socket",
        "own server",
        "another thread",
        "the daemon",
        "not unix",
    ],
)
def test_a_thread_s_daemon_is_the_one_its_terminal_resumes_it_on(monkeypatch, rows, expected):
    monkeypatch.setattr(steering.process_table, "listing", lambda *columns, timeout: rows)

    assert steering.address("thread-1") == expected


def test_no_daemon_is_found_where_processes_cannot_be_listed(monkeypatch):
    def refused(*columns, timeout):
        raise PermissionError("a sandbox refuses to run ps")

    monkeypatch.setattr(steering.process_table, "listing", refused)

    assert steering.address("thread-1") == ""
