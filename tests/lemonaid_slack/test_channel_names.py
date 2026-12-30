import json
import threading
import time

from lemonaid_slack import channel_names


def _wait(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def test_a_slow_lookup_holds_up_no_one_and_its_name_is_kept_once_known():
    release, asked = threading.Event(), []

    def lookup(channel: str) -> str:
        asked.append(channel)
        release.wait(5)
        return f"name-{channel}"

    names = channel_names.Names(lookup)
    began = time.monotonic()
    assert names("C0SLOW") == ""
    assert names("C0OTHER") == ""  # queued behind the slow one, answered at once
    assert time.monotonic() - began < 0.5

    release.set()
    _wait(lambda: names("C0OTHER") == "name-C0OTHER")
    assert names("C0SLOW") == "name-C0SLOW"
    assert asked == ["C0SLOW", "C0OTHER"]
    stored = channel_names.wakes.state_dir() / "channels.json"
    _wait(lambda: stored.exists() and len(json.loads(stored.read_text())) == 2)  # written after
    assert json.loads(stored.read_text()) == {"C0SLOW": "name-C0SLOW", "C0OTHER": "name-C0OTHER"}
    assert channel_names.Names(lambda channel: None)("C0SLOW") == "name-C0SLOW"


def test_a_failed_lookup_is_not_repeated_for_every_event():
    asked: list[str] = []

    def lookup(channel: str) -> None:
        asked.append(channel)

    names = channel_names.Names(lookup)
    names("C0TEAM")
    _wait(lambda: asked == ["C0TEAM"] and "C0TEAM" not in names._asked)
    for _ in range(10):
        assert names("C0TEAM") == ""
    time.sleep(0.1)

    assert asked == ["C0TEAM"]
