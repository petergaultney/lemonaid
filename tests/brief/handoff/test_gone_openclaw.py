"""`--recover` moves the brief of an OpenClaw lemon whose agent was removed to a new session."""

import argparse
import json
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from lemonaid import groups
from lemonaid.brief import attached, identity
from lemonaid.brief.handoff import cli as handoff_cli
from lemonaid.brief.handoff import coordinator, request, transfer
from lemonaid.harness.openclaw import gateway, lemons, sessions, sync
from lemonaid.inbox import db, pins
from lemonaid.messages import store

THREAD = "01a2132a-0c1d-7000-8000-000000000002"
KEY = "agent:removed:dashboard:5a1d"
SOURCE = sessions.channel(KEY)


@pytest.fixture
def gone(setup, monkeypatch, tmp_path):
    """The fixture's brief, held by an OpenClaw lemon of an agent the gateway no longer lists."""
    conn, path = setup
    calls: list[tuple[str, dict]] = []
    monkeypatch.setenv("LEMONAID_BRIEFS_DIR", str(path.parent))
    monkeypatch.delenv("TMUX_PANE", raising=False)
    monkeypatch.setattr(
        sync, "agents", lambda cli: {"main": sync.Agent("main", "Ada", str(tmp_path), True)}
    )
    monkeypatch.setattr(
        gateway,
        "call",
        lambda cli, method, params, timeout: calls.append((method, params)) or {"sessionId": "s"},
    )
    monkeypatch.setattr(
        request.to_brief, "send", Mock(side_effect=AssertionError("no outgoing turn"))
    )
    lemons.register(
        conn,
        sessions.Session(KEY, "s", "removed", "direct", "", 0, 0, 0),
        "",
        None,
        str(tmp_path),
        "openclaw-chat",
        "Source",
    )
    transfer.move(conn, str(path), "claude:old", SOURCE, "test")
    conn.commit()
    return conn, path, calls


def _prepare(conn, destination="openclaw") -> str:
    return request.prepare(conn, destination, source=SOURCE, recover=True)[0]


def _accept(conn, monkeypatch, tmp_path, token, made) -> str:
    target = sessions.channel(made["key"])
    lemons.register(
        conn,
        sessions.Session(made["key"], "s", made["agentId"], "direct", "", 0, 0, 0),
        THREAD,
        None,
        str(tmp_path),
        "openclaw-chat",
        "Replacement",
    )
    monkeypatch.setenv("CODEX_THREAD_ID", THREAD)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / ".openclaw/agents/main/agent/codex-home"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("LEMONAID_CHANNEL", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.setattr(handoff_cli.db, "connect", lambda: nullcontext(conn))
    monkeypatch.setattr(handoff_cli.request.subprocess, "Popen", Mock())
    handoff_cli._cmd(argparse.Namespace(watch=False, to=None, token=token, action="accept"))
    return target


def test_recovery_starts_a_new_session_that_takes_the_brief_and_what_follows_it(
    gone, monkeypatch, tmp_path
):
    conn, path, calls = gone
    original = path.read_text()
    lemon_id = identity.from_path(path)
    groups.store.add(conn, groups.store.create(conn, "test-group"), [lemon_id])
    mail = store.send(store.mailbox_for_id(lemon_id), "unread", "someone")
    token = _prepare(conn)

    report = coordinator.advance(conn, token)

    [(create, made), (send, first)] = calls
    assert (create, send) == ("sessions.create", "chat.send")
    assert made["agentId"] == "main"  # the removed agent has no session to start in
    assert report["phase"] == "launched"
    for said in (
        "replace an OpenClaw lemon whose agent was removed",
        "do not have its conversation",
    ):
        assert said in first["message"]
    assert (
        f"Read {path}" in first["message"] and f"brief handoff accept {token}" in first["message"]
    )
    assert attached.by_channel(conn, [SOURCE])[SOURCE] == path

    target = _accept(conn, monkeypatch, tmp_path, token, made)

    assert attached.by_channel(conn, [target])[target] == path
    assert db.get_by_channel(conn, SOURCE, unread_only=False).status == "archived"
    assert pins.pinned_positions(conn) == {target: 10.0}
    assert db.get_by_channel(conn, target, unread_only=False).name == "Manual name"
    assert conn.execute("SELECT parent_id FROM lemon_parents").fetchone()[0] == "parent.Other"
    assert groups.store.names_of(conn, lemon_id) == ("test-group",)
    assert identity.from_path(path) == lemon_id
    assert path.read_text() == original  # tasks and the rest of the brief are in the file itself
    assert mail.exists() and store.pending_count(store.mailbox_for_id(lemon_id)) == 1


def test_recovery_can_choose_the_receivers_agent(gone, monkeypatch, tmp_path):
    conn, path, calls = gone
    monkeypatch.setattr(
        sync,
        "agents",
        lambda cli: {
            "main": sync.Agent("main", "Ada", str(tmp_path), True),
            "other": sync.Agent("other", "Bo", str(tmp_path), False),
        },
    )

    coordinator.advance(conn, _prepare(conn, "openclaw:other"))

    assert calls[0][1]["agentId"] == "other"


def test_recovery_refuses_a_lemon_whose_agent_is_still_there(gone, monkeypatch, tmp_path):
    conn, path, calls = gone
    monkeypatch.setattr(
        sync,
        "agents",
        lambda cli: {"removed": sync.Agent("removed", "Ada", str(tmp_path), True)},
    )

    with pytest.raises(ValueError, match="still on the gateway"):
        _prepare(conn)

    assert conn.execute("SELECT COUNT(*) FROM brief_handoffs").fetchone()[0] == 0
    assert calls == []


@pytest.mark.parametrize("agents", [{}, None], ids=["no agents listed", "gateway unavailable"])
def test_recovery_refuses_when_it_cannot_confirm_the_agent_is_gone(gone, monkeypatch, agents):
    conn, path, calls = gone

    def listed(cli):
        if agents is None:
            raise sessions.Unavailable("no gateway")
        return agents

    monkeypatch.setattr(sync, "agents", listed)

    with pytest.raises(ValueError, match="agent"):
        _prepare(conn)

    assert conn.execute("SELECT COUNT(*) FROM brief_handoffs").fetchone()[0] == 0


def test_recovery_to_another_harness_is_refused(gone):
    conn, path, calls = gone

    with pytest.raises(ValueError, match="--to openclaw"):
        _prepare(conn, "codex")


def test_a_receiver_that_fails_to_start_leaves_the_brief_with_the_old_lemon(gone, monkeypatch):
    conn, path, calls = gone
    token = _prepare(conn)
    monkeypatch.setattr(gateway, "call", Mock(side_effect=OSError("sessions.create failed")))

    with pytest.raises(OSError):
        coordinator.advance(conn, token)
    error = coordinator.recover_source(conn, request.state.get(conn, token), "failed")

    assert "keeps its brief" in error
    assert request.state.get(conn, token)["phase"] == "failed"
    assert attached.by_channel(conn, [SOURCE])[SOURCE] == path
    assert db.get_by_channel(conn, SOURCE, unread_only=False).status != "archived"


def test_the_cli_runs_it_from_a_plain_shell(gone, monkeypatch, capsys):
    conn, path, calls = gone
    monkeypatch.setattr(handoff_cli.db, "connect", lambda: nullcontext(conn))
    monkeypatch.setattr(handoff_cli.request.subprocess, "Popen", Mock())
    monkeypatch.setattr("sys.stdin", Mock(isatty=lambda: False))

    handoff_cli._cmd(
        argparse.Namespace(
            watch=False,
            to="openclaw",
            brief="",
            source=SOURCE,
            recover=True,
            yes=True,
            token="",
            action=None,
        )
    )

    assert json.loads(capsys.readouterr().out)["phase"] == "launched"


def test_an_agent_that_returns_before_launch_gets_no_second_session(gone, monkeypatch, tmp_path):
    conn, path, calls = gone
    token = _prepare(conn)
    monkeypatch.setattr(
        sync,
        "agents",
        lambda cli: {"removed": sync.Agent("removed", "Ada", str(tmp_path), True)},
    )

    with pytest.raises(ValueError, match="still on the gateway"):
        coordinator.advance(conn, token)

    assert calls == []
    assert attached.by_channel(conn, [SOURCE])[SOURCE] == path


def test_the_prompt_accepts_before_rearming_watches(gone):
    conn, path, calls = gone

    coordinator.advance(conn, _prepare(conn))

    message = calls[1][1]["message"]
    assert message.index("brief handoff accept") < message.index("rearm ## Waiters")


def test_a_refused_recovery_leaves_an_archived_source_archived(gone, monkeypatch, tmp_path):
    conn, path, calls = gone
    db.archive_channel(conn, SOURCE, "quiet", cause="archived", by="user")
    monkeypatch.setattr(
        sync,
        "agents",
        lambda cli: {"removed": sync.Agent("removed", "Ada", str(tmp_path), True)},
    )

    with pytest.raises(ValueError, match="still on the gateway"):
        _prepare(conn)

    assert db.get_by_channel(conn, SOURCE, unread_only=False).status == "archived"


def test_a_failed_first_message_reports_the_token_and_receiver(gone, monkeypatch, capsys):
    conn, path, calls = gone

    def call(cli, method, params, timeout):
        if method == "chat.send":
            raise OSError("timed out")
        return {"sessionId": "s"}

    monkeypatch.setattr(gateway, "call", call)
    monkeypatch.setattr(handoff_cli.db, "connect", lambda: nullcontext(conn))
    monkeypatch.setattr(handoff_cli.request.subprocess, "Popen", Mock())

    with pytest.raises(SystemExit):
        handoff_cli._cmd(
            argparse.Namespace(
                watch=False,
                to="openclaw",
                brief="",
                source=SOURCE,
                recover=True,
                yes=True,
                token="",
                action=None,
            )
        )

    said = json.loads(capsys.readouterr().err)
    assert "timed out" in said["error"]
    assert said["receiver"].startswith("openclaw:agent:main:")
    assert request.state.get(conn, said["token"])["phase"] == "failed"
