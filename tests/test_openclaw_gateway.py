"""Calling the OpenClaw gateway over a held connection, and falling back to the CLI."""

import base64
import hashlib
import json
import queue
import sqlite3
import subprocess
import sys
import threading

import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from websockets import exceptions as websocket_errors

from lemonaid.harness.openclaw import failures, gateway, turns


class _Socket:
    """Answers each request with *answer*, after an event the reader must pass over; with *drop*,
    it has closed."""

    def __init__(self, answer: dict, drop: bool = False) -> None:
        self.answer, self.drop = answer, drop
        self.incoming: queue.Queue = queue.Queue()
        if drop:
            self.incoming.put(None)

    def send(self, text: str) -> None:
        if self.drop:
            raise websocket_errors.ConnectionClosedError(None, None)
        request = json.loads(text)
        self.incoming.put(json.dumps({"type": "event", "event": "tick", "payload": {}}))
        self.incoming.put(
            json.dumps({"type": "res", "id": request["id"], "ok": True, "payload": self.answer})
        )

    def recv(self, timeout: float | None = None) -> str:
        return self.incoming.get(timeout=timeout)

    def __iter__(self):
        while (text := self.incoming.get()) is not None:
            yield text


def _unpadded(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def test_the_device_is_the_key_s_fingerprint_and_signs_the_v3_payload():
    key = ed25519.Ed25519PrivateKey.generate()

    signed = gateway._device(key, "tok", "nonce-1", 1700)

    raw = _unpadded(signed["publicKey"])
    assert signed["id"] == hashlib.sha256(raw).hexdigest()
    payload = (
        f"v3|{signed['id']}|cli|cli|operator|operator.read,operator.write|1700|tok|nonce-1"
        f"|{sys.platform.lower()}|"
    )
    key.public_key().verify(_unpadded(signed["signature"]), payload.encode())


def test_a_held_call_passes_over_events_and_reconnects_once_after_a_drop(monkeypatch):
    sockets = [_Socket({}, drop=True), _Socket({"messages": [1]})]
    monkeypatch.setattr(gateway, "_connect", lambda: (sockets.pop(0), 0))

    held = gateway._Held()

    assert held.call("chat.history", {"sessionKey": "k"}, 5) == {"messages": [1]}
    assert sockets == []


def test_a_held_connection_keeps_the_turns_its_events_say_failed(monkeypatch):
    socket = _Socket({})
    failed = {
        "runId": "r1",
        "stream": "lifecycle",
        "ts": 1795671692929,
        "sessionKey": "agent:main:failing",
    }
    for payload in (
        {**failed, "data": {"phase": "error", "error": "Auth profile unavailable"}},
        {**failed, "runId": "r2", "data": {"phase": "end"}},
    ):
        socket.incoming.put(json.dumps({"type": "event", "event": "agent", "payload": payload}))
    monkeypatch.setattr(gateway, "_connect", lambda: (socket, 0))

    gateway._Held().call("chat.history", {"sessionKey": "k"}, 5)

    assert failures.read("agent:main:failing") == [
        failures.Failure(1795671692929, "Auth profile unavailable")
    ]


def test_a_held_connection_tells_when_a_session_s_turn_runs_and_ends(monkeypatch):
    monkeypatch.setattr(turns, "_ended", {})
    monkeypatch.setattr(turns, "_recorded", {})
    monkeypatch.setattr(turns, "_started", {})
    socket = _Socket({})
    run = {"runId": "r1", "stream": "lifecycle", "ts": 1795671692000, "sessionKey": "agent:main:x"}
    for payload in (
        {**run, "data": {"phase": "start"}},
        {**run, "ts": 1795671693000, "data": {"phase": "end"}},
    ):
        socket.incoming.put(json.dumps({"type": "event", "event": "agent", "payload": payload}))
    monkeypatch.setattr(gateway, "_connect", lambda: (socket, 0))
    told: list[tuple[str, float | None]] = []

    gateway._Held(lambda key, at, *_: told.append((key, at))).call("chat.history", {}, 5)

    assert told == [("agent:main:x", 1795671692.0), ("agent:main:x", None)]


def test_listening_hears_a_turn_before_any_call(monkeypatch):
    monkeypatch.setattr(turns, "_ended", {})
    monkeypatch.setattr(turns, "_recorded", {})
    monkeypatch.setattr(turns, "_started", {})
    monkeypatch.setattr(gateway, "_held", None)
    socket = _Socket({})
    started = {"runId": "r1", "stream": "lifecycle", "ts": 1795671692000, "sessionKey": "k"}
    socket.incoming.put(json.dumps({"type": "event", "event": "agent", "payload": started}))
    monkeypatch.setattr(gateway, "_connect", lambda: (socket, 0))
    told: queue.Queue = queue.Queue()
    gateway.hold(lambda key, at, *_: told.put((key, at)))

    gateway.listen()

    assert told.get(timeout=5) == ("k", 1795671692.0)
    socket.incoming.put(None)


def test_a_held_connection_reconnects_after_its_turn_callback_raises(monkeypatch):
    monkeypatch.setattr(turns, "_ended", {})
    monkeypatch.setattr(turns, "_recorded", {})
    monkeypatch.setattr(turns, "_started", {})
    broken = _Socket({})
    started = {"runId": "r1", "stream": "lifecycle", "ts": 1795671692000, "sessionKey": "k"}
    broken.incoming.put(json.dumps({"type": "event", "event": "agent", "payload": started}))
    sockets = [broken, _Socket({"messages": [1]})]
    monkeypatch.setattr(gateway, "_connect", lambda: (sockets.pop(0), 0))

    entered: list[str] = []

    def locked(key: str, at: float | None, started: float, ended: float) -> None:
        entered.append(key)
        raise sqlite3.OperationalError("database is locked")

    held = gateway._Held(locked)

    assert held.call("chat.history", {}, 5) == {"messages": [1]}
    assert sockets == []
    assert entered == ["k"]


def test_an_error_answer_raises():
    socket = _Socket({})
    socket.send = lambda text: socket.incoming.put(  # type: ignore[method-assign]
        json.dumps(
            {"type": "res", "id": json.loads(text)["id"], "ok": False, "error": {"code": "NOPE"}}
        )
    )

    with pytest.raises(OSError, match="NOPE"):
        gateway._request(socket, "chat.history", {}, 5)


def test_a_held_connection_answers_concurrent_calls_each_with_its_own_reply(monkeypatch):
    monkeypatch.setattr(gateway, "_connect", lambda: (_Socket({"ok": 1}), 0))
    held = gateway._Held()

    results: list[dict] = []
    threads = [
        threading.Thread(target=lambda: results.append(held.call("health", {}, 5)))
        for _ in range(8)
    ]
    for each in threads:
        each.start()
    for each in threads:
        each.join()

    assert results == [{"ok": 1}] * 8


def test_call_falls_back_to_the_cli_when_the_held_connection_fails(monkeypatch):
    def refused() -> None:
        raise OSError("connection refused")

    monkeypatch.setattr(gateway, "_connect", refused)
    monkeypatch.setattr(gateway, "_held", gateway._Held())
    ran = []

    def run(argv, **_):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, '{"messages": []}', "")

    monkeypatch.setattr(gateway.subprocess, "run", run)

    assert gateway.call("openclaw", "chat.history", {"sessionKey": "k"}, 5) == {"messages": []}
    assert ran[0][:4] == ["openclaw", "gateway", "call", "chat.history"]


def test_a_call_kept_off_the_cli_fails_rather_than_fall_back(monkeypatch):
    def refused() -> None:
        raise OSError("connection refused")

    ran = []
    monkeypatch.setattr(gateway.subprocess, "run", lambda argv, **_: ran.append(argv))
    monkeypatch.setattr(gateway, "_connect", refused)
    monkeypatch.setattr(gateway, "_held", gateway._Held())

    with pytest.raises(OSError, match="held gateway connection failed"):
        gateway.call("openclaw", "chat.send", {"sessionKey": "k"}, 5, by_cli=False)

    monkeypatch.setattr(gateway, "_held", None)
    with pytest.raises(OSError, match="holds no gateway connection"):
        gateway.call("openclaw", "chat.send", {"sessionKey": "k"}, 5, by_cli=False)
    assert ran == []


def test_a_refusal_on_the_held_connection_is_not_asked_again_by_the_cli(monkeypatch):
    socket = _Socket({})
    socket.send = lambda text: socket.incoming.put(  # type: ignore[method-assign]
        json.dumps(
            {
                "type": "res",
                "id": json.loads(text)["id"],
                "ok": False,
                "error": {"code": "INVALID_REQUEST", "message": "Session is archived."},
            }
        )
    )
    monkeypatch.setattr(gateway, "_connect", lambda: (socket, 0))
    monkeypatch.setattr(gateway, "_held", gateway._Held())
    ran = []
    monkeypatch.setattr(gateway.subprocess, "run", lambda argv, **_: ran.append(argv))

    with pytest.raises(gateway.Refused, match="INVALID_REQUEST: Session is archived"):
        gateway.call("openclaw", "chat.send", {"sessionKey": "k"}, 5)
    assert ran == []


def test_the_cli_s_failure_says_the_gateway_s_error_from_its_json(monkeypatch):
    printed = json.dumps(
        {"ok": False, "error": {"code": "INVALID_REQUEST", "message": "Session is archived."}}
    )
    monkeypatch.setattr(
        gateway.subprocess,
        "run",
        lambda argv, **_: subprocess.CompletedProcess(argv, 1, printed, ""),
    )

    with pytest.raises(gateway.Refused, match="INVALID_REQUEST: Session is archived"):
        gateway.call("openclaw", "chat.send", {"sessionKey": "k"}, 5)


def test_a_refused_handshake_still_falls_back_to_the_cli(monkeypatch, tmp_path):
    config = tmp_path / "openclaw.json"
    config.write_text(json.dumps({"gateway": {"auth": {"token": "tok"}}}))
    monkeypatch.setenv("OPENCLAW_CONFIG_PATH", str(config))
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))
    socket = _Socket({})
    socket.incoming.put(json.dumps({"type": "event", "payload": {"nonce": "n", "ts": 1700}}))
    socket.send = lambda text: socket.incoming.put(  # type: ignore[method-assign]
        json.dumps(
            {
                "type": "res",
                "id": json.loads(text)["id"],
                "ok": False,
                "error": {"code": "INVALID_REQUEST", "message": "protocol mismatch"},
            }
        )
    )
    socket.close = lambda: None  # type: ignore[attr-defined]
    monkeypatch.setattr(gateway.websocket_client, "connect", lambda *_, **__: socket)
    monkeypatch.setattr(gateway, "_held", gateway._Held())
    ran = []

    def run(argv, **_):
        ran.append(argv)
        return subprocess.CompletedProcess(argv, 0, '{"messages": []}', "")

    monkeypatch.setattr(gateway.subprocess, "run", run)

    assert gateway.call("openclaw", "chat.history", {"sessionKey": "k"}, 5) == {"messages": []}
    assert len(ran) == 1


def test_a_request_over_the_gateway_s_size_is_not_sent_and_says_so(monkeypatch):
    socket = _Socket({})
    monkeypatch.setattr(gateway, "_connect", lambda: (socket, 1024 * 1024))
    monkeypatch.setattr(gateway, "_held", gateway._Held())

    with pytest.raises(gateway.TooLarge, match="too large: 2.0 MB as sent, .* at most 1 MB"):
        gateway.call("openclaw", "chat.send", {"message": "x" * 2 * 1024 * 1024}, 5, by_cli=False)

    assert socket.incoming.empty()
    assert gateway.call("openclaw", "health", {}, 5) == {}


def test_a_lost_reply_then_a_smaller_limit_isnt_reported_as_never_sent(monkeypatch):
    connections = [(_Socket({}, drop=True), 5000), (_Socket({}), 1000)]
    monkeypatch.setattr(gateway, "_connect", lambda: connections.pop(0))

    with pytest.raises(OSError, match="connection dropped") as raised:
        gateway._Held().call("chat.send", {"message": "x" * 2000}, 5)

    assert not isinstance(raised.value, gateway.TooLarge)
