import argparse
import contextlib
import json

from lemonaid.brief import frontmatter, reparent_cli, store
from lemonaid.inbox import db
from lemonaid.lineage import links
from lemonaid.messages import store as messages

from .shared import lemon


def _reparent(capsys, *argv: str) -> dict:
    parser = argparse.ArgumentParser()
    reparent_cli.add_parser(parser.add_subparsers())
    args = parser.parse_args(["reparent", *argv, "--json"])
    with contextlib.suppress(SystemExit):
        args.func(args)

    return json.loads(capsys.readouterr().out)


def _parent_value(name: str) -> object:
    block, _ = frontmatter.split((store.briefs_dir() / f"{name}.md").read_text())
    return frontmatter.readable(block or []).get("parent")


def _messages(lemon_id: str) -> list[str]:
    return [p.read_text() for p in sorted(messages.mailbox_for_id(lemon_id).glob("*.md"))]


def test_reparent_moves_the_link_and_the_brief_and_tells_both(capsys, monkeypatch):
    old, new = lemon("old", "claude:old"), lemon("new", "claude:new")
    child = lemon("child", "claude:child")
    with db.connect() as conn:
        links.set_parent(conn, child, old)
    monkeypatch.setenv("LEMONAID_CHANNEL", "claude:old")

    result = _reparent(capsys, child, "--to", new)

    assert (result["parent"], result["was"]) == (new, old)
    assert _parent_value("child") == new
    with db.connect() as conn:
        assert links.parent_of(conn, child) == new
    [to_child] = _messages(child)
    [to_parent] = _messages(new)
    assert new in to_child
    assert child in to_parent


def test_reparent_refuses_a_cycle(capsys):
    parent, child = lemon("parent"), lemon("child")
    with db.connect() as conn:
        links.set_parent(conn, child, parent)

    result = _reparent(capsys, parent, "--to", child)

    assert "cycle" in result["error"]


def test_a_failed_brief_write_restores_the_old_link(capsys, monkeypatch):
    old, new = lemon("old"), lemon("new")
    child = lemon("child")
    with db.connect() as conn:
        links.set_parent(conn, child, old)

    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(store, "edit", broken)

    result = _reparent(capsys, child, "--to", new)

    assert result["error"] == "disk full"
    with db.connect() as conn:
        assert links.parent_of(conn, child) == old
    assert _messages(child) == _messages(new) == []
