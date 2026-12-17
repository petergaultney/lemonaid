"""A lemon running a filter program over a channel's events: lemonaid's source poller asking
the Slack plugin, which runs a real filter process and reads the events this test's process
serves as the socket's owner."""

import json
import os
import sys
import textwrap
import threading
import time
from collections import abc
from pathlib import Path

import pytest

from lemonaid.plugins import processes
from lemonaid.sources import plugin, problems
from lemonaid.watch import source_events
from lemonaid_slack import (
    api,
    events,
    filter_process,
    filters,
    follow,
    gateway,
    gateway_socket,
    session,
    stream_hub,
)

from ..lemonaid_slack.shared import CHANNEL, SESSION, Slack, post

SLACK = plugin.defaults()[0]
OTHER = "C0ELSE"
POST = "1794857990.000002"
REPLY = "1794857995.000003"


@pytest.fixture(autouse=True)
def socket_without_slack(monkeypatch):
    """The socket counts as installed, but no process here ever opens one."""
    monkeypatch.setattr(gateway_socket, "available", lambda: True)
    monkeypatch.setattr(gateway, "tick", lambda *args: None)
    monkeypatch.setattr(session, "load", lambda: SESSION)
    monkeypatch.setattr(
        api, "call", lambda current, method, **params: {"channel": {"name": "team"}}
    )


@pytest.fixture(autouse=True)
def hub() -> abc.Iterator[stream_hub.Hub]:
    """This process owns the socket's lock, as another lemonaid process would, so the plugin
    under test reads its streams from here."""
    state = gateway.State()
    assert gateway._claim(state)
    gateway._serve(state, 0.0)
    assert state.hub is not None
    yield state.hub
    gateway.join(state)


def _readers(hub: stream_hub.Hub, count: int, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while len(hub._live("")) != count:
        assert time.monotonic() < deadline, f"{len(hub._live(''))} readers, not {count}"
        time.sleep(0.02)


def _program(name: str, body: str) -> Path:
    path = filters.default_folder() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\n" + textwrap.dedent(body))
    path.chmod(0o755)
    return path


_WATCHER = """
    import json, os, sys
    open("pid", "w").write(str(os.getpid()))
    print("watcher started", file=sys.stderr, flush=True)
    seen = []
    for line in sys.stdin:
        record = json.loads(line)
        if record["type"] == "gap":
            continue
        if record["type"] == "reaction_added" and record["reaction"] == "eyes":
            print(f"eyes on {record['link']}", flush=True)
        seen.append(record["type"])
        if len(seen) == 3:
            print("3 events: " + " ".join(seen), flush=True)
"""


def _poller(tmp_path, delivered: list, name: str, *kinds: str) -> source_events.Poller:
    directory = tmp_path / "cursors" / "lemon.Ann" / "slack"
    directory.mkdir(parents=True, exist_ok=True)
    args = (CHANNEL.link, "--filter", name, *(w for kind in kinds for w in ("--event", kind)))

    def tell(problem: str) -> None:
        problems.tell_once(directory.parent, "slack", problem, delivered.append)

    return source_events.Poller(
        SLACK,
        args,
        follow.parse(args).target,
        False,
        directory,
        "lemon.Ann",
        delivered.append,
        tell,
        lambda: problems.heard_again(directory.parent, "slack"),
    )


def _until(poll: source_events.Poller, delivered: list, *wanted: str, timeout=10.0) -> str:
    """Poll whenever the plugin says ready until every *wanted* text was delivered."""
    deadline = time.monotonic() + timeout
    while not all(any(w in message for message in delivered) for w in wanted):
        assert time.monotonic() < deadline, f"never delivered {wanted}: {delivered}"
        poll.next_at = 0
        poll()
        time.sleep(0.05)
    return "\n".join(delivered)


def _listen(hub: stream_hub.Hub, frames: list[dict]) -> None:
    """Run the gateway's listener over a socket that hands it *frames*."""
    pending, stop = [json.dumps(f) for f in frames], threading.Event()

    class Socket:
        def recv(self, timeout=None):
            if not pending:
                stop.set()
                raise TimeoutError
            return pending.pop(0)

        def send(self, message):
            pass

    gateway._listen(Socket(), SESSION, gateway.wakes.session_generation(), stop, 0, lambda: hub)


def _reaction(channel: str, emoji: str, ts: str = POST) -> dict:
    item = {"type": "message", "channel": channel, "ts": ts}
    return {"type": "reaction_added", "user": "U0ANN", "reaction": emoji, "item": item}


def _pid(directory: Path, other: int = 0) -> int:
    """The pid the filter wrote in its working directory, once it differs from *other*."""
    deadline = time.monotonic() + 10
    while True:
        try:
            if (pid := int((directory / "pid").read_text() or 0)) and pid != other:
                return pid
        except FileNotFoundError:
            pass
        assert time.monotonic() < deadline, "the filter never started"
        time.sleep(0.02)


def _gone(pid: int, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_a_filter_hears_only_its_channel_and_kinds_and_only_what_it_prints_wakes_the_lemon(
    tmp_path, hub
):
    _program("eyes", _WATCHER)
    delivered: list = []
    poll = _poller(tmp_path, delivered, "eyes", "reaction_added", "message")
    poll()  # starts the filter and its stream
    assert delivered == []
    pid = _pid(filters.default_folder())
    _readers(hub, 1)

    _listen(
        hub,
        [
            _reaction(OTHER, "eyes"),
            _reaction(CHANNEL.channel, "eyes"),
            {"type": "message", "channel": CHANNEL.channel, "ts": REPLY, "thread_ts": POST},
            {"type": "user_typing", "channel": CHANNEL.channel},
            _reaction(CHANNEL.channel, "+1"),
            {
                "type": "message",
                "channel": CHANNEL.channel,
                "ts": "1794857999.000004",
                "text": "hi",
            },
        ],
    )

    text = _until(poll, delivered, "3 events")
    assert (
        f"eyes on https://acme.slack.com/archives/{CHANNEL.channel}/p{POST.replace('.', '')}"
        in text
    )
    assert "3 events: reaction_added reaction_added message" in text  # no reply, no other channel
    assert OTHER not in text and "watcher started" not in text  # stderr stays in the log

    poll.close()
    assert _gone(pid)
    _readers(hub, 0)


def test_a_filter_that_fails_is_reported_once_and_runs_again_once_its_program_changes(
    tmp_path, hub
):
    body = """
        import os, sys
        open("pid", "w").write(str(os.getpid()))
        sys.stdin.readline()
        print("boom", file=sys.stderr, flush=True)
        sys.exit(3)
    """
    _program("failing", body)
    delivered: list = []
    poll = _poller(tmp_path, delivered, "failing")
    poll()
    first = _pid(filters.default_folder())
    _readers(hub, 1)
    hub.broadcast(events.gap("a test gap"))

    text = _until(poll, delivered, "exited with status 3")
    assert "boom" in text
    poll.next_at = 0
    poll()
    assert len(delivered) == 1 and _pid(filters.default_folder()) == first

    time.sleep(0.01)
    _program("failing", body.replace("sys.exit(3)", "sys.exit(4)"))
    poll.next_at = 0
    poll()
    _pid(filters.default_folder(), other=first)  # the edited program runs
    _readers(hub, 1)  # on the same stream, not a second one
    poll.close()
    _readers(hub, 0)


def test_a_filter_that_stops_reading_drops_its_events_without_holding_up_other_watches(
    tmp_path, monkeypatch, hub
):
    monkeypatch.setattr(filter_process, "_QUEUE", 2)
    _program(
        "stuck",
        """
        import os, time
        open("pid", "w").write(str(os.getpid()))
        time.sleep(120)
        """,
    )
    delivered: list = []
    poll = _poller(tmp_path, delivered, "stuck")
    poll()
    pid = _pid(filters.default_folder())
    _readers(hub, 1)
    big = "x" * 30000
    for n in range(10):
        ts = f"17948580{n:02d}.000001"
        hub.deliver({"type": "message", "channel": CHANNEL.channel, "ts": ts, "text": big})

    _until(poll, delivered, "is not reading its input")

    fake = Slack(posts=[post(POST, "old")])
    monkeypatch.setattr(api, "call", fake)
    plain_dir = tmp_path / "cursors" / "lemon.Sam" / "slack"
    plain_dir.mkdir(parents=True)
    plain = source_events.Poller(
        SLACK,
        (CHANNEL.link,),
        CHANNEL.target,
        False,
        plain_dir,
        "lemon.Sam",
        [].append,
        lambda p: None,
        lambda: None,
    )
    started = time.monotonic()
    plain()
    assert time.monotonic() - started < 2 and fake.fetches() == 1

    poll.close()
    plain.close()
    assert _gone(pid)  # it never read its stdin, so it was terminated


def test_a_brief_line_naming_a_program_outside_the_filters_folder_runs_nothing(tmp_path):
    outside = tmp_path / "outside"
    outside.write_text(f"#!{sys.executable}\nopen('ran', 'w')\n")
    outside.chmod(0o755)
    delivered: list = []
    for name in ("nope", str(outside), "../outside"):
        _poller(tmp_path, delivered, name)()

    missing, absolute, relative = delivered
    assert "no executable program at" in missing and str(filters.default_folder()) in missing
    assert "is not in" in absolute and "is not in" in relative
    assert not (tmp_path / "ran").exists()


def test_a_filter_needs_the_socket(tmp_path, monkeypatch):
    monkeypatch.setattr(gateway_socket, "available", lambda: False)
    _program("eyes", _WATCHER)
    delivered: list = []
    _poller(tmp_path, delivered, "eyes")()

    [problem] = delivered
    assert "reads lemonaid's Slack socket" in problem
    assert not (filters.default_folder() / "pid").exists()


_STUCK = """
    import os, time
    open("pid", "w").write(str(os.getpid()))
    time.sleep(120)
"""


def test_closing_the_plugin_ends_a_filter_that_ignores_its_input_and_one_still_stopping(
    tmp_path,
):
    _program("a/stuck", _STUCK)
    _program("b/stuck", _STUCK)
    forgotten, running = _poller(tmp_path, [], "a/stuck"), _poller(tmp_path, [], "b/stuck")
    forgotten()
    running()
    pids = [_pid(filters.default_folder() / "a"), _pid(filters.default_folder() / "b")]

    forgotten.close()  # its graceful stop is still waiting when the plugin goes
    processes.close()

    assert all(_gone(pid, timeout=1.0) for pid in pids)


def test_each_filter_watch_hears_of_its_own_trouble_once_beside_a_healthy_one(tmp_path):
    _program("eyes", _WATCHER)
    delivered: list = []
    healthy = _poller(tmp_path, delivered, "eyes")
    missing = [_poller(tmp_path, delivered, name) for name in ("nope", "gone")]
    for _ in range(3):
        for poll in (healthy, *missing):
            poll.next_at = 0
            poll()

    assert sorted(m.count("no executable program") for m in delivered) == [1, 1]
    assert any("/nope" in m for m in delivered) and any("/gone" in m for m in delivered)
    for poll in (healthy, *missing):
        poll.close()


def test_a_program_that_cannot_start_is_reported_once_and_runs_once_restored(tmp_path, hub):
    program = _program("eyes", _WATCHER)
    text = program.read_text()
    program.write_text("#!/nonexistent/python\n")
    delivered: list = []
    poll = _poller(tmp_path, delivered, "eyes")
    for _ in range(2):
        poll.next_at = 0
        poll()

    [notice] = delivered
    assert "could not start" in notice and str(program) in notice
    time.sleep(0.5)
    assert not hub._live("")  # no stream opened for it

    time.sleep(0.01)
    program.write_text(text)
    poll.next_at = 0
    poll()
    _pid(filters.default_folder())
    poll.close()
