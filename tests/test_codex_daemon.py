"""The daemon client against a websocket server on a unix socket, as Codex's daemon serves."""

import json
import os
import tempfile
import threading
from pathlib import Path

import pytest
from websockets.sync import server

from lemonaid.harness.codex import daemon


@pytest.fixture
def loaded() -> list[str]:
    """The threads the fake daemon holds."""
    return []


@pytest.fixture
def fake_daemon(loaded):
    """A daemon that answers each request and records it. Its socket is under /tmp, since
    a unix socket's path is limited to about 100 bytes."""
    directory = tempfile.TemporaryDirectory(dir="/tmp")
    socket = Path(directory.name) / "control.sock"
    seen: list[dict] = []
    config = {"projects": {}}

    def handle(connection):
        for raw in connection:
            request = json.loads(raw)
            seen.append(request)
            if "id" not in request:
                continue

            connection.send(json.dumps({"method": "remoteControl/status/changed", "params": {}}))
            result = {
                "initialize": {},
                "config/read": {"config": config},
                "thread/start": {"thread": {"id": "thread-1"}},
                "thread/name/set": {},
                "thread/resume": {"thread": {"id": "thread-1"}},
                "thread/loaded/list": {"data": loaded},
                "turn/interrupt": {},
                "thread/settings/update": {},
            }[request["method"]]
            connection.send(json.dumps({"id": request["id"], "result": result}))

    with server.unix_serve(handle, str(socket)) as served:
        thread = threading.Thread(target=served.serve_forever, daemon=True)
        thread.start()
        yield f"unix://{socket}", seen, config
        served.shutdown()
    directory.cleanup()


def _methods(seen: list[dict]) -> list[str]:
    return [each["method"] for each in seen if "id" in each]


_TRUSTED = {"trust_level": "trusted"}


def test_a_thread_is_created_and_named_in_a_trusted_folder(fake_daemon):
    address, seen, config = fake_daemon
    config["projects"]["/w/a"] = _TRUSTED

    assert daemon.create_thread(address, {"cwd": "/w/a"}, "Ada")[0] == "thread-1"

    assert _methods(seen) == [
        "initialize",
        "config/read",
        "config/read",
        "thread/start",
        "thread/name/set",
    ]


def _started(seen: list[dict]) -> dict:
    return next(each["params"] for each in seen if each.get("method") == "thread/start")


def test_a_new_thread_asks_to_write_its_folder_so_codex_saves_its_trust(fake_daemon):
    address, seen, _ = fake_daemon

    _, started = daemon.create_thread(address, {"cwd": "/w/new-worktree"}, "Ada")

    assert _started(seen)["sandbox"] == started["sandbox"] == "workspace-write"


@pytest.mark.parametrize(
    ("given", "configured", "sandbox"),
    [
        ({"sandbox": "read-only"}, {}, "read-only"),
        ({}, {"sandbox_mode": "read-only"}, None),
        ({}, {"default_permissions": "locked"}, None),
        ({"config": {"sandbox_mode": "read-only"}}, {}, None),
        ({"config": {"default_permissions": "locked"}}, {}, None),
    ],
)
def test_a_sandbox_the_line_or_config_chooses_is_kept(fake_daemon, given, configured, sandbox):
    address, seen, config = fake_daemon
    config.update(configured)

    daemon.create_thread(address, {"cwd": "/w/a", **given}, "Ada")

    assert _started(seen).get("sandbox") == sandbox


def test_a_folder_without_its_own_entry_is_left_to_codex(fake_daemon):
    address, seen, config = fake_daemon
    config["projects"]["/w"] = {"trust_level": "untrusted"}

    daemon.resume_thread(address, {"threadId": "thread-1", "cwd": "/w/a"})

    assert _methods(seen) == ["initialize", "config/read", "thread/resume"]


@pytest.mark.parametrize("entry", [{"trust_level": "untrusted"}, {}])
def test_a_folder_s_own_entry_wins_over_a_trusted_parent(fake_daemon, entry):
    address, seen, config = fake_daemon
    config["projects"].update({"/w": _TRUSTED, "/w/a": entry})

    with pytest.raises(daemon.Untrusted, match="doesn't trust /w/a"):
        daemon.create_thread(address, {"cwd": "/w/a"}, "Ada")

    assert "thread/start" not in _methods(seen)


def test_a_folder_s_real_path_is_looked_up_first(fake_daemon, tmp_path):
    address, seen, config = fake_daemon
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real)
    config["projects"].update(
        {os.path.realpath(real): {"trust_level": "untrusted"}, str(alias): _TRUSTED}
    )

    with pytest.raises(daemon.Untrusted):
        daemon.resume_thread(address, {"threadId": "thread-1", "cwd": str(alias)})

    assert "thread/resume" not in _methods(seen)


def test_a_transfer_needs_the_folder_s_own_trusted_entry(fake_daemon):
    address, _, config = fake_daemon
    config["projects"]["/w/a"] = _TRUSTED

    daemon.require_trust(address, "/w/a", interactive=False)


def test_a_transfer_into_a_folder_trusted_only_by_a_parent_is_refused(fake_daemon):
    address, _, config = fake_daemon
    config["projects"]["/w"] = _TRUSTED

    with pytest.raises(daemon.Untrusted, match="--interactive"):
        daemon.require_trust(address, "/w/a", interactive=False)


def test_an_interactive_transfer_accepts_a_folder_without_an_entry(fake_daemon):
    address, _, _ = fake_daemon

    daemon.require_trust(address, "/w/a", interactive=True)


def test_an_interactive_transfer_still_refuses_an_untrusting_entry(fake_daemon):
    address, _, config = fake_daemon
    config["projects"]["/w/a"] = {"trust_level": "untrusted"}

    with pytest.raises(daemon.Untrusted, match="doesn't trust /w/a"):
        daemon.require_trust(address, "/w/a", interactive=True)


def test_an_error_from_the_daemon_is_reported(tmp_path):
    with pytest.raises(daemon.Unreachable):
        daemon.wait_unloaded(f"unix://{tmp_path / 'missing.sock'}", "t", 0)


def test_the_default_address_is_the_codex_home_s_socket(monkeypatch, tmp_path):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    assert daemon.socket_path("unix://") == (
        tmp_path / "app-server-control" / "app-server-control.sock"
    )
    assert daemon.socket_path("unix:///x.sock") == Path("/x.sock")


def test_ending_a_held_thread_interrupts_whatever_turn_it_runs(fake_daemon, loaded):
    address, seen, _ = fake_daemon
    loaded.append("thread-1")

    assert daemon.interrupt(address, "thread-1")
    assert [each["params"] for each in seen if each.get("method") == "turn/interrupt"] == [
        {"threadId": "thread-1", "turnId": ""}
    ]


def test_a_thread_the_daemon_does_not_hold_is_left_alone(fake_daemon):
    address, seen, _ = fake_daemon

    assert not daemon.interrupt(address, "thread-1")
    assert "turn/interrupt" not in _methods(seen)


def test_no_daemon_is_started_to_interrupt_a_thread(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon, "_start", lambda: pytest.fail("started the daemon"))

    assert not daemon.interrupt(f"unix://{tmp_path / 'missing.sock'}", "thread-1")


def test_set_model_asks_for_the_experimental_request_it_needs(fake_daemon):
    address, seen, _ = fake_daemon

    daemon.set_model(address, "thread-1", "gpt-6-luna", "medium")

    assert seen[0]["params"]["capabilities"] == {"experimentalApi": True}
    assert seen[-1]["method"] == "thread/settings/update"
    assert seen[-1]["params"] == {
        "threadId": "thread-1",
        "model": "gpt-6-luna",
        "effort": "medium",
    }
