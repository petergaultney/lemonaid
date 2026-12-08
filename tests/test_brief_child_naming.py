"""The opt-in namer runs only for a configured caller's own child."""

import argparse
import contextlib
import json
import sys
from pathlib import Path

import pytest

from lemonaid.brief import attached, identity, store, write_cli
from lemonaid.inbox import db
from lemonaid.launch import handoff

_LEAD = "BlessBar.lead"
_WORKER = "RidgeEel.worker"


def _brief(slug: str, text: str) -> Path:
    path = store.briefs_dir() / f"2026-12-08-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def naming(monkeypatch, tmp_path):
    for role, brief_id in (("lead", _LEAD), ("worker", _WORKER)):
        path = _brief(role, f"# {role}\n\nBrief-ID: {brief_id}\n")
        with db.connect() as conn:
            channel = f"claude:{role}"
            db.add(conn, channel, "", metadata={})
            attached.attach(conn, channel, path)
            identity.ensure(conn, path)
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:lead")
    request = tmp_path / "request.json"
    script = (
        "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(sys.stdin.read());"
        "print('SparkTea\\nClearInk')"
    )
    command = json.dumps([sys.executable, "-c", script, str(request)])
    (tmp_path / "config.toml").write_text(
        f'[brief]\nname = "printf AuditFox"\nchild_name_command = {command}\n'
        f'child_name_callers = ["{_LEAD}"]\n'
    )
    return request


def _new(capsys, *argv: str) -> dict:
    parser = argparse.ArgumentParser()
    write_cli.add_parsers(parser.add_subparsers())
    args = parser.parse_args(["new", "--child", "--json", *argv])
    with contextlib.suppress(SystemExit):
        args.func(args)

    return json.loads(capsys.readouterr().out)


def test_default_commands_do_not_call_the_namer(naming, capsys):
    assert _new(capsys, "Ordinary child")["lemon_id"] == "AuditFox.ordinary-child"
    path = _brief("prepared", "# Prepared\n")
    given, error = handoff.prepare(str(path), "", "")
    assert not error
    assert given.lemon_id == ""
    assert not naming.exists()


def test_only_the_actual_lead_can_opt_in(naming, capsys, monkeypatch):
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:worker")
    result = _new(capsys, "--parent", _LEAD, "--semantic-name", "Wrong caller")
    assert "only to configured callers" in result["error"]
    path = _brief("prepared", "# Prepared\n")
    given, error = handoff.prepare(str(path), "self", "", semantic_name=True)
    assert not given.lemon_id
    assert "only to configured callers" in error
    assert not naming.exists()


def test_prepared_brief_uses_its_goal_and_reserves_the_next_free_pair(naming, capsys):
    assert _new(capsys, "--semantic-name", "Own child")["lemon_id"] == "SparkTea.own-child"
    path = _brief("prepared", "# Goal\n\n## Goal\nClear cache\n\n## Limits\nPrivate detail\n")
    given, error = handoff.prepare(str(path), "self", "", semantic_name=True)
    assert not error
    assert given.lemon_id == identity.from_path(path) == "ClearInk.prepared"
    assert json.loads(naming.read_text()) == {"title": "Goal", "goal": "Clear cache"}

    naming.unlink()
    retried, error = handoff.prepare(str(path), "self", "", semantic_name=True)
    assert not error
    assert retried.lemon_id == given.lemon_id
    assert not naming.exists()


def test_manual_words_take_precedence(naming, capsys):
    result = _new(capsys, "--name-words", "check,web", "--semantic-name", "Manual child")
    assert result["lemon_id"] == "CheckWeb.manual-child"
    assert not naming.exists()


def test_failed_namer_falls_back_to_the_normal_allocator(naming, capsys, tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(
        f'[brief]\nname = "printf AuditFox"\nchild_name_command = ["/missing/namer"]\n'
        f'child_name_callers = ["{_LEAD}"]\n'
    )

    result = _new(capsys, "--semantic-name", "Fallback child")

    assert result["lemon_id"] == "AuditFox.fallback-child"
