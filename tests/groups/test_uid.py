"""A group's `uid` names it for good, so a machine that follows it never follows another."""

import pytest

from lemonaid.groups import snapshot, store
from lemonaid.inbox import db
from lemonaid.inbox.migrations import m038_add_lasting_ids
from lemonaid.remote_groves import selections


@pytest.fixture
def conn(tmp_path):
    with db.connect(tmp_path / "lemonaid.db") as opened:
        yield opened


def test_a_rename_keeps_it_and_a_later_group_never_gets_it(conn):
    store.create(conn, "herbs")
    group = store.create(conn, "mint")
    renamed = store.rename(conn, group, "sage")
    assert renamed.uid == group.uid != ""
    store.delete(conn, renamed)
    later = store.create(conn, "sage")
    assert later.group_id == group.group_id  # as SQLite numbers them
    assert later.uid != group.uid


def test_a_name_made_again_after_its_group_emptied_is_a_new_group(conn):
    group = store.create(conn, "mint")
    store.add(conn, group, ["MintLeaf.tea"])
    store.remove(conn, group, ["MintLeaf.tea"])
    assert store.create(conn, "mint").uid != group.uid


def test_undoing_a_delete_brings_it_back(conn):
    group = store.create(conn, "mint")
    before = snapshot.capture(conn, [group.group_id])
    store.delete(conn, group)
    after = snapshot.capture(conn, [group.group_id])
    snapshot.restore(conn, snapshot.Change(before, after))
    assert store.find(conn, "mint").uid == group.uid


def test_groups_from_before_uids_each_get_one(conn):
    store.create(conn, "mint")
    store.create(conn, "sage")
    conn.execute("UPDATE lemon_groups SET uid = ''")
    m038_add_lasting_ids.migrate(conn)
    assert len({g.uid for g in store.all_groups(conn)} - {""}) == 2


def test_a_group_with_only_another_groves_lemons_is_still_itself_when_made_again(conn):
    group = store.create(conn, "mint")
    chosen = selections.Selection("g1", "lemon", "SageWise.tea", "SageWise", group.uid)
    selections.add(conn, [chosen])
    assert selections.groups_in_use(conn) == {group.uid}
    assert store.create(conn, "mint").uid == group.uid

    selections.remove(conn, chosen)
    assert store.create(conn, "mint").uid != group.uid
