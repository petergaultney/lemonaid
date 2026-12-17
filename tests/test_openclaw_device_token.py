"""lemonaid signs in to the OpenClaw gateway with its device's own token once it has one."""

import json
import queue
import stat

import pytest

from lemonaid.harness.openclaw import device_token, gateway


class _Gateway:
    """Answers each sign-in with *answer(auth)*: a hello payload, or a refusal's detail code."""

    def __init__(self, answer) -> None:
        self.answer, self.sign_ins = answer, []

    def connect(self, *_, **__):
        gateway_ = self
        incoming: queue.Queue = queue.Queue()
        incoming.put(json.dumps({"type": "event", "payload": {"nonce": "n", "ts": 1700}}))

        class _Socket:
            def send(self, text: str) -> None:
                request = json.loads(text)
                auth = request["params"]["auth"]
                gateway_.sign_ins.append(auth)
                answer = gateway_.answer(auth)
                frame = (
                    {"ok": True, "payload": answer}
                    if isinstance(answer, dict)
                    else {
                        "ok": False,
                        "error": {
                            "code": "INVALID_REQUEST",
                            "message": "refused",
                            "details": {"code": answer},
                        },
                    }
                )
                incoming.put(json.dumps({"type": "res", "id": request["id"], **frame}))

            def recv(self, timeout=None) -> str:
                return incoming.get(timeout=timeout)

            def close(self) -> None:
                pass

        return _Socket()


def _hello(token: str) -> dict:
    return {"auth": {"method": "token", "role": "operator", "deviceToken": token}}


@pytest.fixture
def state(monkeypatch, tmp_path):
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path))
    return tmp_path


def _gateway(monkeypatch, tmp_path, token, answer) -> _Gateway:
    config = tmp_path / "openclaw.json"
    config.write_text(json.dumps({"gateway": {"auth": {"token": token}}}))
    monkeypatch.setenv("OPENCLAW_CONFIG_PATH", str(config))
    found = _Gateway(answer)
    monkeypatch.setattr(gateway.websocket_client, "connect", found.connect)
    return found


def test_the_first_sign_in_uses_the_shared_token_and_keeps_the_device_s(monkeypatch, state):
    found = _gateway(monkeypatch, state, "shared", lambda auth: _hello("dev-1"))

    gateway._connect()

    assert found.sign_ins == [{"token": "shared"}]
    kept = state / "openclaw-device-token"
    assert kept.read_text() == "dev-1"
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600


def test_a_device_with_a_token_needs_no_shared_one(monkeypatch, state):
    (state / "openclaw-device-token").write_text("dev-1")
    secret_ref = {"source": "store", "id": "gateway-token"}
    found = _gateway(monkeypatch, state, secret_ref, lambda auth: _hello("dev-1"))

    gateway._connect()

    assert found.sign_ins == [{"deviceToken": "dev-1"}]


def test_a_refused_device_token_is_forgotten_for_the_shared_one(monkeypatch, state):
    (state / "openclaw-device-token").write_text("revoked")
    found = _gateway(
        monkeypatch,
        state,
        "shared",
        lambda auth: "AUTH_DEVICE_TOKEN_MISMATCH" if "deviceToken" in auth else _hello("dev-2"),
    )

    gateway._connect()

    assert found.sign_ins == [{"deviceToken": "revoked"}, {"token": "shared"}]
    assert (state / "openclaw-device-token").read_text() == "dev-2"


def test_without_either_token_it_says_why(monkeypatch, state):
    found = _gateway(monkeypatch, state, {"source": "store"}, lambda auth: _hello("x"))

    with pytest.raises(OSError, match="no device token yet"):
        gateway._connect()
    assert found.sign_ins == []


def test_a_refusal_for_another_reason_keeps_the_device_token(monkeypatch, state):
    (state / "openclaw-device-token").write_text("dev-1")
    found = _gateway(monkeypatch, state, {"source": "store"}, lambda auth: "OPERATOR_ACCESS_DENIED")

    with pytest.raises(OSError, match="refused lemonaid's connection"):
        gateway._connect()

    assert found.sign_ins == [{"deviceToken": "dev-1"}]
    assert (state / "openclaw-device-token").read_text() == "dev-1"


def test_a_stale_refusal_leaves_a_replacement_another_process_saved(state):
    (state / "openclaw-device-token").write_text("dev-2")

    device_token.forget(state, "dev-1")

    assert device_token.saved(state) == "dev-2"
