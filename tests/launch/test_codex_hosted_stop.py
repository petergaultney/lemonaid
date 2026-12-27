"""Finding and stopping the threads of ending Codex lemons on the shared daemon."""

import pytest

from lemonaid.harness.claude import launch_args
from lemonaid.harness.codex import daemon, location, processes
from lemonaid.inbox import db
from lemonaid.launch import codex_hosted_stop
from lemonaid.launch.restart import state


def _row(channel: str, hosted: bool | None) -> db.Notification:
    metadata = {} if hosted is None else {location.DAEMON_KEY: hosted}
    return db.Notification(id=1, channel=channel, message="", metadata=metadata)


@pytest.fixture
def terminals(monkeypatch):
    """{pid: argv} of the Codex terminals running, each on the thread its `resume` names."""
    running: dict[int, list[str]] = {}
    monkeypatch.setattr(
        processes,
        "running",
        lambda max_age=0.0: [
            processes.Running(argv[argv.index("resume") + 1], "ttys001", "codex", pid, "0")
            for pid, argv in running.items()
        ],
    )
    monkeypatch.setattr(launch_args, "argv", lambda pid: running.get(pid, []))
    return running


def test_a_hosted_lemon_s_thread_is_found_on_the_daemon_its_terminal_joined(terminals):
    terminals[7] = ["codex", "resume", "t1", "--remote", "unix:///tmp/other.sock"]

    assert codex_hosted_stop.find([_row("codex:t1", True)]) == {"t1": "unix:///tmp/other.sock"}


def test_a_hosted_thread_without_a_terminal_is_looked_for_on_the_default_daemon(terminals):
    assert codex_hosted_stop.find([_row("codex:t1", True)]) == {"t1": daemon.SCHEME}


def test_a_hosted_thread_without_a_terminal_keeps_the_daemon_it_was_started_on(terminals):
    exited = {"pid": 999999, "parent": 1, "tty": "ttys099", "started": "", "executable": "codex"}
    argv = ["codex", "resume", "t1", "--remote", "unix:///tmp/other.sock"]
    state.write("native-" + state.key("codex:t1") + ".json", {"identity": exited, "argv": argv})

    assert codex_hosted_stop.find([_row("codex:t1", True)]) == {"t1": "unix:///tmp/other.sock"}


def test_lemons_not_on_the_daemon_are_left_out(monkeypatch):
    monkeypatch.setattr(processes, "running", lambda max_age=0.0: pytest.fail("listed processes"))

    rows = [_row("codex:t1", False), _row("codex:t2", None), _row("claude:c1", True)]
    assert codex_hosted_stop.find(rows) == {}


def test_each_thread_the_daemon_held_is_reported_interrupted(monkeypatch):
    asked = []

    def interrupt(address, thread):
        asked.append((address, thread))
        if thread == "gone":
            raise daemon.Unreachable("no answer")
        return thread == "held"

    monkeypatch.setattr(daemon, "interrupt", interrupt)

    lines = codex_hosted_stop.stop({"held": "unix://", "unloaded": "unix://", "gone": "unix://"})
    assert asked == [("unix://", "held"), ("unix://", "unloaded"), ("unix://", "gone")]
    assert lines == [
        "interrupted its Codex thread held on the Codex daemon",
        "left its Codex thread gone on the Codex daemon: no answer",
    ]
