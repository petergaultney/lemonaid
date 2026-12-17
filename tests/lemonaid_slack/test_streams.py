import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from lemonaid_slack import stream_hub, streams

POST = "1794857990.000002"


def _record(channel: str = "C0TEAM", **more) -> dict:
    return {"type": "message", "channel": channel, "ts": POST, **more}


def _until(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def _received(reader: streams.Reader, count: int) -> list[dict]:
    found: list[dict] = []
    _until(lambda: found.extend(reader.drain()) or len(found) >= count)
    time.sleep(0.1)
    return [*found, *reader.drain()]


@pytest.fixture
def hub():
    served = stream_hub.Hub()
    yield served
    served.close()


def _readers(hub: stream_hub.Hub, *channel_lists: list[str]) -> list[streams.Reader]:
    readers = [streams.Reader(channels) for channels in channel_lists]
    _until(lambda: len(hub._live("")) == len(readers))
    return readers


def test_each_reader_gets_the_events_of_the_channels_it_named_once(hub):
    ann, sam, bob = _readers(hub, ["C0TEAM", "C0ELSE"], ["C0TEAM"], ["C0ELSE"])

    assert hub.deliver(_record()) == 2
    assert hub.deliver(_record("C0ELSE")) == 2
    assert hub.deliver(_record("C0NONE")) == 0
    assert _received(ann, 2) == [_record(), _record("C0ELSE")]
    assert _received(sam, 1) == [_record()]
    assert _received(bob, 1) == [_record("C0ELSE")]
    for reader in (ann, sam, bob):
        reader.close()


def test_a_reader_of_all_channels_gets_every_channel(hub):
    [everything] = _readers(hub, [streams.ALL])

    hub.deliver(_record())
    hub.deliver(_record("C0ELSE"))

    assert _received(everything, 2) == [_record(), _record("C0ELSE")]
    everything.close()


def test_a_channel_is_named_only_when_someone_reads_it(hub):
    asked: list[str] = []

    def name(channel: str) -> str:
        asked.append(channel)
        return "team"

    [ann] = _readers(hub, ["C0TEAM"])
    hub.deliver(_record("C0ELSE"), name)
    hub.deliver(_record(), name)

    assert asked == ["C0TEAM"]
    assert _received(ann, 1) == [_record(channel_name="team")]
    ann.close()


def test_a_broadcast_reaches_every_reader_once_whatever_its_channels(hub):
    ann, sam = _readers(hub, ["C0TEAM"], ["C0ELSE"])

    hub.broadcast({"type": "gap", "reason": "socket connected"})

    for reader in (ann, sam):
        assert _received(reader, 1) == [
            {"type": "gap", "reason": "socket connected", "channel": ""}
        ]
        reader.close()


def test_a_reader_that_hangs_up_or_dies_is_forgotten_at_once(hub):
    ann, sam = _readers(hub, ["C0TEAM"], ["C0TEAM"])
    ann.close()
    _until(lambda: len(hub._live("")) == 1)

    dying = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; from lemonaid_slack import streams; streams.Reader(['C0TEAM']);"
            " time.sleep(60)",
        ],
        env=os.environ,
    )
    _until(lambda: len(hub._live("")) == 2, timeout=10)
    dying.kill()
    dying.wait()

    _until(lambda: len(hub._live("")) == 1)
    assert hub.deliver(_record()) == 1
    sam.close()


def test_events_a_reader_had_no_room_for_leave_a_gap_where_they_were_lost(hub, monkeypatch):
    monkeypatch.setattr(streams, "_HELD", 2)
    [ann] = _readers(hub, ["C0TEAM"])

    for text in "ABCD":
        hub.deliver(_record(text=text))
    _until(lambda: ann._dropped == 2)  # A and B held, C and D not
    first = ann.drain()
    hub.deliver(_record(text="E"))
    then = _received(ann, 1)

    assert [r.get("text") or r["type"] for r in first] == ["A", "B", "gap"]
    assert first[-1]["dropped"] == 2
    assert then == [_record(text="E")]
    ann.close()


def test_events_the_hub_had_no_room_for_leave_a_gap_where_they_were_lost(monkeypatch):
    monkeypatch.setattr(stream_hub, "_QUEUE", 2)
    ours, theirs = socket.socketpair()
    client = stream_hub._Client(ours, ["C0TEAM"])
    for text in "ABCD":
        client.put(_record(text=text))  # C and D find the queue full
    client.queue.get_nowait()  # as the sender takes A and B
    client.queue.get_nowait()
    client.put(_record(text="E"))
    client.queue.put_nowait(None)
    client.send()

    lines = [streams.json.loads(line) for line in theirs.makefile("rb")]
    assert [r.get("text") or r["type"] for r in lines] == ["gap", "E"]
    assert lines[0]["dropped"] == 2


def test_a_reader_reconnects_with_a_gap_when_another_process_takes_over():
    first = stream_hub.Hub()
    [ann] = _readers(first, ["C0TEAM"])
    first.deliver(_record(text="before"))
    assert _received(ann, 1) == [_record(text="before")]
    first.close()

    second = stream_hub.Hub()
    _until(lambda: second._live(""), timeout=5)
    second.deliver(_record(text="after"))

    gap, after = _received(ann, 2)
    assert gap["type"] == "gap" and "took over" in gap["reason"]
    assert after == _record(text="after")
    ann.close()
    second.close()


def test_only_the_user_can_reach_the_socket_and_it_is_gone_once_closed(hub):
    path = streams.address()

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert len(bytes(path)) < 104
    hub.close()
    assert not path.exists()


def test_another_process_reads_what_this_one_serves(hub, tmp_path):
    out = tmp_path / "out"
    script = (
        "import json, sys, time\n"
        "from lemonaid_slack import streams\n"
        "reader, found = streams.Reader(['C0TEAM']), []\n"
        "while not found:\n"
        "    found = reader.drain(); time.sleep(0.02)\n"
        "open(sys.argv[1], 'w').write(json.dumps(found))\n"
    )
    child = subprocess.Popen([sys.executable, "-c", script, str(out)], env=os.environ)
    _until(lambda: hub._live("C0TEAM"), timeout=10)
    hub.deliver(_record())
    child.wait(10)

    assert streams.json.loads(out.read_text()) == [_record()]


def test_a_reader_tells_its_channels_only_to_a_socket_of_its_own_users(monkeypatch, tmp_path):
    folder = Path(tempfile.mkdtemp(prefix="ls-", dir="/tmp"))  # not the folder real readers share
    path = folder / "slack.sock"
    monkeypatch.setattr(streams, "address", lambda: path)
    hub = stream_hub.Hub()
    assert streams.ours(path, os.getuid())
    assert not streams.ours(path, os.getuid() + 1)  # as if another account made the folder
    (tmp_path / "link").symlink_to(path.parent)
    assert not streams.ours(tmp_path / "link" / path.name, os.getuid())

    path.parent.chmod(0o755)
    try:
        reader = streams.Reader(["C0TEAM"])
        time.sleep(0.6)
        assert not hub._live("")  # it never connected, so sent nothing
    finally:
        path.parent.chmod(0o700)
    _until(lambda: hub._live(""))
    reader.close()
    hub.close()
    folder.rmdir()


def test_a_reader_says_when_no_process_serves_events(monkeypatch):
    monkeypatch.setattr(streams, "_OUTAGE", 0.3)
    reader = streams.Reader(["C0TEAM"])

    [gap] = _received(reader, 1)
    assert gap["type"] == "gap" and "no lemonaid process" in gap["reason"]
    time.sleep(0.5)
    assert reader.drain() == []  # said once per outage
    hub = stream_hub.Hub()
    _until(lambda: hub._live(""))
    hub.deliver(_record())
    assert _received(reader, 1) == [_record()]  # no second gap on recovery
    reader.close()
    hub.close()
