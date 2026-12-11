import sqlite3

import pytest

from lemonaid import groups
from lemonaid.brief import store as brief_store
from lemonaid.inbox import db
from tests.lineage.shared import lemon

from .shared import create_also, run


def _groups_of(capsys, lemon_id: str) -> list[str]:
    return [
        g["name"] for g in run(capsys, "group", "list", "--lemon", lemon_id, "--json")["groups"]
    ]


def test_join_takes_a_lemon_out_of_its_other_groups(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    run(capsys, "group", "create", "B", "--json")

    moved = run(capsys, "group", "join", "B", one, "--json")

    assert moved["left"] == {one: ["A"]}
    assert _groups_of(capsys, one) == ["B"]


def test_join_a_group_it_is_already_in_still_leaves_the_others(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    create_also(capsys, "B", one)

    moved = run(capsys, "group", "join", "B", one, "--json")

    assert moved["added"] == []
    assert _groups_of(capsys, one) == ["B"]


def test_add_refuses_a_lemon_that_is_in_another_group(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    run(capsys, "group", "create", "B", "--json")

    refused = run(capsys, "group", "add", "B", one, "--json")

    assert "group join" in refused["error"]
    assert _groups_of(capsys, one) == ["A"]


def test_add_also_keeps_the_other_groups(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    run(capsys, "group", "create", "B", "--json")

    run(capsys, "group", "add", "B", one, "--also", "--json")

    assert _groups_of(capsys, one) == ["A", "B"]


def test_add_needs_no_flag_for_a_lemon_in_no_other_group(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "B", "--json")

    assert run(capsys, "group", "add", "B", one, "--json")["added"] == [one]


def test_tree_moves_every_descendant(capsys):
    lead, child = lemon("lead"), lemon("child")
    run(capsys, "lemon", "parent", child, "--set", lead, "--json")
    run(capsys, "group", "create", "A", lead, child, "--json")
    run(capsys, "group", "create", "B", "--json")

    run(capsys, "group", "join", "B", lead, "--tree", "--json")

    assert _groups_of(capsys, lead) == ["B"]
    assert _groups_of(capsys, child) == ["B"]


def test_create_with_members_moves_them(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")

    run(capsys, "group", "create", "B", one, "--json")

    assert _groups_of(capsys, one) == ["B"]


def test_a_join_that_fails_midway_leaves_every_membership(capsys, monkeypatch):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    run(capsys, "group", "create", "B", "--json")

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as patched:
        patched.setattr(groups.store, "_join", broken)
        with pytest.raises(sqlite3.OperationalError):
            run(capsys, "group", "join", "B", one, "--json")

    assert _groups_of(capsys, one) == ["A"]


def test_a_second_add_sees_the_first_adds_membership(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", "--json")
    run(capsys, "group", "create", "B", "--json")

    with db.connect() as first, db.connect() as second:
        groups.placing.add(first, "A", [one], also=False)
        with pytest.raises(groups.store.GroupError):
            groups.placing.add(second, "B", [one], also=False)


def test_retrying_a_join_rewrites_a_stale_brief_line(capsys):
    one = lemon("one")
    run(capsys, "group", "create", "A", one, "--json")
    run(capsys, "group", "create", "B", "--json")
    run(capsys, "group", "join", "B", one, "--json")
    path = brief_store.briefs_dir() / "one.md"
    path.write_text(groups.line.written(path.read_text(), ("A",)))

    run(capsys, "group", "join", "B", one, "--json")

    assert groups.line.read(path.read_text()) == ("B",)
