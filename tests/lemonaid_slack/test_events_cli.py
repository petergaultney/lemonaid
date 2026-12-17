import io
import json
import threading
import time
import types

import pytest

from lemonaid_slack import api, events_cli, gateway, session, stream_hub

from .shared import CHANNEL, SESSION, THREAD, Slack

REPLY = "1794857995.000003"


def test_the_stream_prints_the_chosen_events_of_its_channels_and_hangs_up(monkeypatch):
    ticks: list[bool] = []
    monkeypatch.setattr(gateway, "tick", lambda state, following, settings: ticks.append(following))
    hub = stream_hub.Hub()
    out, stop = io.StringIO(), threading.Event()
    listening = threading.Thread(
        target=events_cli.stream, args=([CHANNEL.channel], {"reaction_added"}, out, stop)
    )
    listening.start()
    deadline = time.monotonic() + 5
    while not hub._live(CHANNEL.channel):
        assert time.monotonic() < deadline
        time.sleep(0.01)

    item = {"type": "message", "channel": CHANNEL.channel, "ts": REPLY}
    hub.deliver({"type": "reaction_added", "channel": CHANNEL.channel, "ts": REPLY, "event": item})
    hub.deliver({"type": "message", "channel": CHANNEL.channel, "ts": REPLY})
    assert hub.deliver({"type": "reaction_added", "channel": "C0ELSE", "ts": REPLY}) == 0
    time.sleep(1.2)
    stop.set()
    listening.join(5)

    [line] = out.getvalue().splitlines()
    assert json.loads(line)["type"] == "reaction_added" and ticks and all(ticks)
    deadline = time.monotonic() + 5
    while hub._live(""):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    hub.close()


@pytest.fixture
def slack(monkeypatch):
    fake = Slack()
    monkeypatch.setattr(api, "call", fake)
    monkeypatch.setattr(session, "load", lambda: SESSION)
    return fake


def test_message_finds_a_reply_by_its_own_ts(slack, monkeypatch, capsys):
    reply = {
        "ts": REPLY,
        "thread_ts": THREAD.ts,
        "user": "U0ANN",
        "text": "ship it",
        "reactions": [{"name": "eyes", "count": 1, "users": ["U0SAM"]}],
    }
    slack.replies.append(reply)
    link = f"https://acme.slack.com/archives/{CHANNEL.channel}/p{REPLY.replace('.', '')}"

    events_cli._cmd_message(types.SimpleNamespace(link=link, json=True))

    found = json.loads(capsys.readouterr().out)
    assert (found["author"], found["text"], found["thread_ts"]) == ("Ann", "ship it", THREAD.ts)
    assert found["reactions"] == [{"name": "eyes", "count": 1, "users": ["U0SAM"]}]
    assert all(method in api.READ_METHODS for method, _ in slack.calls)


def test_message_says_when_slack_has_none(slack):
    link = f"https://acme.slack.com/archives/{CHANNEL.channel}/p1794857000000001"
    with pytest.raises(SystemExit, match="has no message"):
        events_cli._cmd_message(types.SimpleNamespace(link=link, json=False))
