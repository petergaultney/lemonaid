import contextlib
import dataclasses
import json
import threading
import time

import pytest

from lemonaid.inbox import db
from lemonaid_slack import (
    api,
    gateway,
    gateway_socket,
    presence,
    session,
    signed_out,
    stream_hub,
    streams,
    wakes,
)
from lemonaid_slack.config import SlackConfig

from .shared import CHANNEL, SESSION, THREAD, Keychain

OTHER = ("C0ELSE", "1794850000.000001")


class _Socket:
    """Hands out *frames*, then sets *stop*, as the user leaving would."""

    def __init__(self, frames: list[dict], stop: threading.Event) -> None:
        self.frames, self.stop, self.sent = [json.dumps(f) for f in frames], stop, []

    def recv(self, timeout: float | None = None) -> str:
        if not self.frames:
            self.stop.set()
            raise TimeoutError

        return self.frames.pop(0)

    def send(self, message: str) -> None:
        self.sent.append(message)


def _until(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(session, "load", lambda: SESSION)


def _follow_once(frames: list[dict], hub: stream_hub.Hub | None = None) -> _Socket:
    stop = threading.Event()
    socket = _Socket(frames, stop)

    @contextlib.contextmanager
    def connect(address: str, cookie: str):
        assert (
            address.startswith("wss://wss-primary.slack.com/") and cookie == f"d={SESSION.cookie}"
        )
        yield socket

    gateway.follow(stop, 0, connect, lambda: hub)
    return socket


def test_a_message_in_a_followed_thread_wakes_its_followers_and_no_others():
    wakes.follow(THREAD.channel, THREAD.ts, "lemon.Ann")
    before = wakes.stamp(THREAD.channel, THREAD.ts)
    time.sleep(0.01)

    def event(channel: str, thread: str, nested: bool = False) -> dict:
        found = {"type": "message", "channel": channel, "ts": "1794857999.000001"}
        return (
            {**found, "message": {"thread_ts": thread}}
            if nested
            else {**found, "thread_ts": thread}
        )

    gateway._signal(event(*OTHER))
    assert not wakes.wake_path(*OTHER).exists()
    assert wakes.stamp(THREAD.channel, THREAD.ts) == before

    gateway._signal(event(THREAD.channel, THREAD.ts, nested=True))  # an edit names it inside
    assert wakes.stamp(THREAD.channel, THREAD.ts) > before


def test_a_message_posted_in_a_followed_channel_wakes_its_followers_and_a_reply_does_not():
    wakes.follow(CHANNEL.channel, CHANNEL.ts, "lemon.Ann")
    before = wakes.stamp(CHANNEL.channel, CHANNEL.ts)
    time.sleep(0.01)
    posted = {"type": "message", "channel": CHANNEL.channel, "ts": "1794857999.000001"}

    gateway._signal({**posted, "thread_ts": THREAD.ts})
    assert wakes.stamp(CHANNEL.channel, CHANNEL.ts) == before

    gateway._signal({**posted, "thread_ts": THREAD.ts, "subtype": "thread_broadcast"})
    broadcast = wakes.stamp(CHANNEL.channel, CHANNEL.ts)
    assert broadcast > before
    time.sleep(0.01)

    gateway._signal(posted)
    assert wakes.stamp(CHANNEL.channel, CHANNEL.ts) > broadcast


def test_each_connect_wakes_everything_followed_and_the_beat_ends_with_the_socket(signed_in):
    wakes.follow(THREAD.channel, THREAD.ts, "lemon.Ann")
    wakes.follow(CHANNEL.channel, CHANNEL.ts, "lemon.Sam")
    before = [wakes.stamp(c.channel, c.ts) for c in (THREAD, CHANNEL)]
    time.sleep(0.01)

    _follow_once([])

    after = [wakes.stamp(c.channel, c.ts) for c in (THREAD, CHANNEL)]
    assert all(a > b for a, b in zip(after, before, strict=True))  # catching up what it missed
    assert not wakes.gateway_up()


def test_a_refused_socket_with_a_session_slack_refuses_pauses_slack_and_tells_the_user(
    signed_in, monkeypatch
):
    stop = threading.Event()

    def refuse(address: str, cookie: str):
        stop.set()
        raise gateway_socket.Refused("HTTP 401")

    def call(current, method, **params):
        assert method == "auth.test"
        raise api.Expired("auth.test: invalid_auth")

    monkeypatch.setattr(api, "call", call)

    gateway.follow(stop, 0, refuse)

    assert signed_out.refused(SESSION)
    with db.connect() as conn:
        row = db.get_by_channel(conn, signed_out.CHANNEL, unread_only=False)
    assert row is not None and "lemonaid slack signin" in row.message


def test_one_process_holds_the_socket_while_it_follows_anything_and_push_is_on(monkeypatch):
    started: list[threading.Event] = []

    def follow(stop: threading.Event, presence_every: float, hub) -> None:
        started.append(stop)
        stop.wait(5)

    monkeypatch.setattr(gateway, "follow", follow)
    monkeypatch.setattr(gateway_socket, "available", lambda: True)
    state, other = gateway.State(), gateway.State()

    gateway.tick(state, False, SlackConfig())
    assert started == []

    gateway.tick(state, True, SlackConfig())
    gateway.tick(other, True, SlackConfig())  # another plugin process finds the lock held
    assert len(started) == 1 and not started[0].is_set()

    gateway.tick(state, True, SlackConfig(push=False))
    assert started[0].is_set()
    gateway.join(state)
    gateway.tick(other, True, SlackConfig())  # and takes it once the first lets go
    assert len(started) == 2
    gateway.join(other)


@pytest.mark.parametrize("change", ["removed", "replaced"])
def test_an_open_socket_closes_once_the_saved_session_is_removed_or_replaced(monkeypatch, change):
    monkeypatch.setattr(session, "_MAC", True)
    monkeypatch.setattr(session, "_run", Keychain())
    session.save(SESSION)
    used: list[session.Session] = []
    monkeypatch.setattr(presence, "record", used.append)
    stop = threading.Event()

    class _Changing(_Socket):
        def recv(self, timeout: float | None = None) -> str:
            if change == "removed":
                session.delete()
            else:
                session.save(dataclasses.replace(SESSION, token="xoxc-new", captured_at=2000.0))
            stop.set()  # so the test ends after one connection
            return json.dumps({"type": "hello"})

    @contextlib.contextmanager
    def connect(address: str, cookie: str):
        yield _Changing([], stop)

    gateway.follow(stop, 1, connect)

    assert used == []  # due at once, but the old session was gone before it could be used
    assert not wakes.gateway_up()


def test_each_connect_tells_stream_readers_of_a_gap_and_forwards_their_channels_events(
    signed_in, monkeypatch
):
    asked: list[tuple[str, dict]] = []

    def call(current, method, **params):
        asked.append((method, params))
        return {"channel": {"name": "team"}}

    monkeypatch.setattr(api, "call", call)
    hub, ann = stream_hub.Hub(), streams.Reader([CHANNEL.channel])
    _until(lambda: hub._live(""))
    item = {"type": "message", "channel": CHANNEL.channel, "ts": THREAD.ts}

    _follow_once(
        [
            {"type": "reaction_added", "user": "U0SAM", "reaction": "eyes", "item": item},
            {"type": "reaction_added", "reaction": "eyes", "item": {**item, "channel": OTHER[0]}},
            {"type": "user_typing", "channel": CHANNEL.channel},
        ],
        hub,
    )

    received: list[dict] = []
    _until(lambda: received.extend(ann.drain()) or len(received) >= 2)
    ann.close()
    hub.close()
    gap, reaction = received
    assert gap["type"] == "gap" and "connected" in gap["reason"]
    assert (reaction["type"], reaction["ts"], reaction["user"]) == (
        "reaction_added",
        THREAD.ts,
        "U0SAM",
    )
    assert reaction["channel_name"] == ""  # looked up in the background, for later events
    _until(lambda: asked)
    assert asked == [("conversations.info", {"channel": CHANNEL.channel})]  # not OTHER's
    assert (
        reaction["link"]
        == f"https://acme.slack.com/archives/{CHANNEL.channel}/p{THREAD.ts.replace('.', '')}"
    )


def test_the_socket_owner_serves_streams_again_once_it_can(monkeypatch):
    seen: list = []

    def follow(stop: threading.Event, presence_every: float, hub) -> None:
        seen.append(hub)
        stop.wait(5)

    failing = [OSError("address in use")]
    real = stream_hub.Hub

    def hub() -> stream_hub.Hub:
        if failing:
            raise failing.pop()
        return real()

    monkeypatch.setattr(gateway, "follow", follow)
    monkeypatch.setattr(gateway_socket, "available", lambda: True)
    monkeypatch.setattr(stream_hub, "Hub", hub)
    monkeypatch.setattr(gateway, "_FIRST_RETRY", 0.0)
    state = gateway.State(hub_delay=0.0)

    gateway.tick(state, True, SlackConfig())
    assert state.hub is None and seen and seen[0]() is None  # the socket runs without streams
    gateway.tick(state, True, SlackConfig())

    assert state.hub is not None and seen[0]() is state.hub  # the running listener sees it
    gateway.join(state)
