"""A toss interrupts its hosted Codex lemons' threads from the reaper, which outlives the
caller, since the caller may be one of those lemons."""

import json
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

import pytest
from websockets.sync import server

from lemonaid.config import PlaceRoot
from lemonaid.harness.codex import daemon
from lemonaid.places import ownership, teardown


@pytest.fixture
def fake_daemon():
    """A daemon holding thread t1 that records each turn/interrupt. Its socket is under
    /tmp, since a unix socket's path is limited to about 100 bytes."""
    directory = tempfile.TemporaryDirectory(dir="/tmp")
    socket = Path(directory.name) / "control.sock"
    interrupted: list[dict] = []

    def handle(connection):
        for raw in connection:
            request = json.loads(raw)
            if "id" not in request:
                continue

            if request["method"] == "turn/interrupt":
                interrupted.append(request["params"])
            result = {"thread/loaded/list": {"data": ["t1"]}}.get(request["method"], {})
            connection.send(json.dumps({"id": request["id"], "result": result}))

    with server.unix_serve(handle, str(socket)) as served:
        threading.Thread(target=served.serve_forever, daemon=True).start()
        yield f"unix://{socket}", interrupted
        served.shutdown()
    directory.cleanup()


def test_the_reaper_interrupts_after_killing_the_session_and_before_releasing(
    monkeypatch, tmp_path
):
    run = []
    monkeypatch.setattr(teardown.subprocess, "run", lambda argv, **kwargs: run.append(argv))
    place = ownership.Place("k", PlaceRoot(path=tmp_path, destroy="release {key}"), tmp_path)

    teardown._spawn_reaper("doomed", [place], tmp_path, hosted={"t1": "unix:///x.sock"})

    script = run[0][-1]
    interrupt = script.index("codex interrupt t1 --address unix:///x.sock")
    assert script.index("kill-session -t =doomed") < interrupt < script.index("release k")


def test_toss_itself_never_reaches_the_daemon(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon, "interrupt", lambda *a: pytest.fail("the caller interrupted"))
    monkeypatch.setattr(teardown.codex_hosted_stop, "find", lambda rows: {"t1": "unix:///x.sock"})
    spawned = []
    monkeypatch.setattr(teardown, "_spawn_reaper", lambda *a: spawned.append(a))

    assert teardown.toss("", []) is None
    assert spawned[0][-1] == {"t1": "unix:///x.sock"}


def test_a_hosted_thread_is_interrupted_once_its_session_is_gone(
    monkeypatch, tmp_path, fake_daemon
):
    if not shutil.which("tmux"):
        pytest.skip("tmux not installed")

    address, interrupted = fake_daemon
    name = f"lemonaid-reaper-test-{uuid.uuid4().hex[:8]}"

    def tmux(*args):
        return subprocess.run(["tmux", "-L", name, *args], capture_output=True, text=True)

    started = tmux("-f", "/dev/null", "new-session", "-d", "-s", "doomed", "sleep", "30")
    if started.returncode != 0:
        pytest.skip(f"cannot start tmux: {started.stderr.strip()}")

    socket = tmux("display-message", "-p", "-t", "doomed", "#{socket_path}").stdout.strip()
    monkeypatch.setenv("TMUX", f"{socket},0,0")
    monkeypatch.setattr(teardown, "reap_log_path", lambda: tmp_path / "reap.log")
    try:
        assert teardown._spawn_reaper("doomed", [], tmp_path, hosted={"t1": address}) is None

        deadline = time.monotonic() + 15
        while tmux("has-session", "-t", "=_lma_reap_doomed").returncode == 0:
            assert time.monotonic() < deadline, "reaper session did not remove itself"
            time.sleep(0.05)

        assert tmux("has-session", "-t", "=doomed").returncode != 0
        assert interrupted == [{"threadId": "t1", "turnId": ""}]
        assert "interrupted Codex thread t1" in (tmp_path / "reap.log").read_text()
    finally:
        tmux("kill-server")
