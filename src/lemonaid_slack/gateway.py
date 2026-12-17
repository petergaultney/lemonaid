"""The machine's one Slack socket: the web client's own gateway websocket, opened with the
user's session, which says when a message arrives in a thread or channel some lemon follows.

For thread and channel watches it only signals (`wakes.signal`): each follower then fetches
what is new from its own cursor, since the socket has no replay, and on each connect the
gateway signals everything followed, so a message sent while it was down is fetched then.
Channel streams, which filters and `lemonaid slack events` read, get the events themselves
from the same process (`stream_hub.Hub`), with a gap record on each connect, since what the socket
missed is lost. One plugin process holds it (`tick`), while that process follows or streams
something, `[slack] push` is on and the `slack` extra is installed.
"""

import dataclasses
import fcntl
import json
import logging
import threading
import time
import typing as ty
import urllib.parse

from . import (
    api,
    channel_names,
    events,
    gateway_socket,
    presence,
    session,
    signed_out,
    stream_hub,
    wakes,
)
from .config import SlackConfig

_log = logging.getLogger("lemonaid_slack.gateway")

_PING = 20.0
_BEAT = 15.0
_FIRST_RETRY = 5.0
_LAST_RETRY = 300.0
_SIGNED_OUT_CHECK = 30.0
_LINGER = 300.0  # the socket stays up this long after the last follower stops


def _parse(raw: str | bytes) -> dict:
    try:
        event = json.loads(raw)
    except ValueError:
        return {}

    return event if isinstance(event, dict) else {}


def _signal(event: dict) -> None:
    """Signal the thread a message event belongs to, and its channel for a message posted
    there."""
    if event.get("type") == "message":
        channel = event.get("channel", "")
        thread = event.get("thread_ts") or (event.get("message") or {}).get("thread_ts")
        if thread and wakes.signal(channel, thread):
            _log.info("reply in a followed thread %s %s", channel, thread)
        if (not thread or event.get("subtype") == "thread_broadcast") and wakes.signal(channel, ""):
            _log.info("message in a followed channel %s", channel)


def _forward(
    event: dict, workspace: str, name: ty.Callable[[str], str], hub: stream_hub.Hub | None
) -> None:
    if hub is not None and (record := events.record(event, workspace)) is not None:
        hub.deliver(record, name)


def _listen(
    socket: gateway_socket.Socket,
    current: session.Session,
    generation: str,
    stop: threading.Event,
    every: float,
    hub: ty.Callable[[], stream_hub.Hub | None],
) -> None:
    """Until *stop*, Slack's goodbye, or the saved session replaced, removed or refused."""
    wakes.beat()
    for channel, ts in wakes.followed(time.time()):
        wakes.signal(channel, ts)
    if (serving := hub()) is not None:
        serving.broadcast(events.gap("Slack's socket connected; events before it may be missing"))
    workspace = urllib.parse.urlparse(current.api_url).hostname or ""
    channel_name = channel_names.Names(lambda channel: channel_names.fetch(current, channel))
    beat_at = ping_at = presence_at = time.monotonic() - every
    pings = 0
    while not stop.is_set():
        try:
            raw = socket.recv(timeout=1.0)
        except TimeoutError:
            raw = ""
        if wakes.session_generation() != generation or signed_out.refused(current):
            _log.info("the saved Slack session changed; closing the socket")
            return

        now = time.monotonic()
        if now - beat_at >= _BEAT:
            wakes.beat()
            beat_at = now
        if now - ping_at >= _PING:
            pings += 1
            socket.send(json.dumps({"id": pings, "type": "ping"}))
            ping_at = now
        if every and now - presence_at >= every:
            presence.record(current)
            presence_at = now
        if not raw:
            continue

        event = _parse(raw)
        _signal(event)
        _forward(event, workspace, channel_name, hub())
        if event.get("type") == "goodbye":
            return


def follow(
    stop: threading.Event,
    presence_every: float,
    connect: gateway_socket.Connect = gateway_socket.connect,
    hub: ty.Callable[[], stream_hub.Hub | None] = lambda: None,
) -> None:
    """Keep the socket up until *stop*, reconnecting with backoff."""
    delay = _FIRST_RETRY
    while not stop.is_set():
        generation = wakes.session_generation()
        try:
            current = session.load()
        except session.KeychainError as error:
            _log.warning("cannot read the Slack session: %s", error)
            current = None
        if current is None or signed_out.refused(current):
            stop.wait(_SIGNED_OUT_CHECK)
            continue

        try:
            with connect(gateway_socket.url(current), f"d={current.cookie}") as socket:
                _log.info("Slack socket up")
                delay = _FIRST_RETRY
                _listen(socket, current, generation, stop, presence_every, hub)
        except gateway_socket.Refused as error:
            _log.warning("Slack refused the socket: %s", error)
            try:
                api.call(current, "auth.test")
            except api.Expired:
                signed_out.mark(current)
            except (api.Failed, api.Unavailable) as checked:
                _log.warning("could not check the Slack session: %s", checked)
        except api.Expired:
            signed_out.mark(current)
        except (OSError, ValueError) as error:
            _log.warning("Slack socket down: %s", error)
        finally:
            wakes.went_down()
        stop.wait(delay)
        delay = min(delay * 2, _LAST_RETRY)


@dataclasses.dataclass
class State:
    wanted_at: float = 0.0
    thread: threading.Thread | None = None
    stop: threading.Event = dataclasses.field(default_factory=threading.Event)
    lock: ty.TextIO | None = None  # held while this process may hold the socket
    hub: stream_hub.Hub | None = None  # serves channel streams while the lock is held
    hub_at: float = 0.0  # when to try serving them again after a failure
    hub_delay: float = _FIRST_RETRY


def _claim(state: State) -> bool:
    """Whether this process holds the socket's lock: one plugin process holds the socket for
    every lemonaid process on the machine, and the others hear it through the wake files."""
    if state.lock is not None:
        return True

    path = wakes.state_dir() / "gateway.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return False

    state.lock = lock
    return True


def _serve(state: State, now: float) -> None:
    """Serve channel streams while holding the lock, trying again with backoff after a failure."""
    if state.hub is not None or now < state.hub_at:
        return

    try:
        state.hub = stream_hub.Hub()
    except OSError as error:
        _log.warning("cannot serve Slack channel streams, trying again later: %s", error)
        state.hub_at = now + state.hub_delay
        state.hub_delay = min(state.hub_delay * 2, _LAST_RETRY)
        return

    state.hub_delay = _FIRST_RETRY


def _release(state: State) -> None:
    if state.lock is not None and (state.thread is None or not state.thread.is_alive()):
        if state.hub is not None:
            state.hub.close()
            state.hub = None
        state.hub_at, state.hub_delay = 0.0, _FIRST_RETRY
        state.lock.close()
        state.lock = None


def tick(state: State, following: bool, settings: SlackConfig) -> None:
    """Hold the socket while this process follows anything, and drop it `_LINGER` after it
    stops."""
    now = time.monotonic()
    push = settings.push and gateway_socket.available()
    if push and following:
        state.wanted_at = now
        alive = state.thread is not None and state.thread.is_alive()
        if state.lock is not None or (not alive and _claim(state)):
            _serve(state, now)  # first, so the socket's first gap reaches readers
        if not alive and state.lock is not None:
            state.stop = threading.Event()
            state.thread = threading.Thread(
                target=follow,
                args=(state.stop, settings.presence_every),
                kwargs={"hub": lambda: state.hub},
                name="slack-gateway",
                daemon=True,
            )
            state.thread.start()
    elif not push or now - state.wanted_at >= _LINGER:
        state.stop.set()
    _release(state)


def join(state: State) -> None:
    state.stop.set()
    if state.hub is not None:
        state.hub.close()  # now, even if the socket's thread outlives the wait below
        state.hub = None
    if state.thread is not None:
        state.thread.join(timeout=5)
    _release(state)
