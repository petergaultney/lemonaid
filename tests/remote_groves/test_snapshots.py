import dataclasses
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from lemonaid.grove import from_json
from lemonaid.grove.source import tree_ids
from lemonaid.grove.tui import frame, keys
from lemonaid.grove.window import data
from lemonaid.remote_groves import connections, find, snapshots
from lemonaid.stand.pairing import store
from tests.grove.shared import lemon, tree
from tests.remote_groves import shared


def _sent(grove) -> dict:
    return json.loads(json.dumps(data.shown(grove)))


def _saved(monkeypatch, name="Orchard", url="https://orchard:8770", heard=1000.0):
    connection = connections.save(url, name, "secret")
    snapshots.keep(connection, _sent(shared.grove(monkeypatch)), heard)
    return connection


def test_a_grove_sent_as_json_is_drawn_as_its_own_machine_draws_it(monkeypatch):
    grove = shared.grove(monkeypatch)

    read = from_json.grove(_sent(grove))

    assert read.blocks == grove.blocks
    assert read.arrangement.plots == grove.arrangement.plots
    assert read.arrangement.trees == grove.arrangement.trees
    for where in (keys.Where(), keys.Where(block="1", digits="1")):
        frame.render(read, where, 160, 50, 0.0)


def test_a_grove_from_another_version_is_read_without_the_fields_it_lacks(monkeypatch):
    sent = _sent(shared.grove(monkeypatch))
    one = sent["blocks"][0]["trees"][0]["lemons"][0]
    for gone in ("lemon_id", "quiet", "born"):
        del one[gone]
    one["flavor"] = "new"

    assert from_json.grove(sent).blocks[0].trees[0].lemons[0].lemon_id == ""


def test_what_is_not_a_grove_is_refused():
    with pytest.raises(ValueError):
        from_json.grove({"blocks": [{"digit": "1"}]})


def test_a_grove_unheard_from_is_offline_but_still_there(monkeypatch):
    connection = _saved(monkeypatch)

    assert [r.problem for r in snapshots.read(1010.0)] == [""]
    assert [r.problem for r in snapshots.read(1000.0 + snapshots.STALE_SECONDS)] == [
        "no word from it"
    ]
    snapshots.lost(connection, "refused", 1000.0 + snapshots.STALE_SECONDS)
    (lost,) = snapshots.read(1001.0)
    assert (lost.problem, lost.heard) == ("refused", 1000.0)
    assert len(lost.grove.blocks) == 2


def test_search_finds_lemons_on_every_connected_grove(monkeypatch):
    _saved(monkeypatch)
    _saved(monkeypatch, "Meadow", "https://meadow:8770")

    found = find.matching(snapshots.read(1000.0), "sagewise")

    assert [(f.remote.name, f.key, f.lemon.channel) for f in found] == [
        ("Orchard", f"1.{found[0].key[2]}1", "codex:m2"),
        ("Meadow", f"1.{found[1].key[2]}1", "codex:m2"),
    ]
    assert found[0].page == "https://orchard:8770/lemon?channel=codex%3Am2"


def test_search_leaves_out_another_machines_bookmarks(monkeypatch):
    mark = dataclasses.replace(lemon("mark:1", "MintMark"), bookmark=True)
    connection = _saved(monkeypatch)
    snapshots.keep(
        connection, _sent(shared.grove(monkeypatch, shared.garden(tree("bench", mark)))), 2000.0
    )

    assert find.matching(snapshots.read(1000.0), "mintmark") == []


def test_a_connection_file_is_its_owners_alone(monkeypatch):
    connection = _saved(monkeypatch)

    kept = [store.folder() / "connected.json", *connection.folder.iterdir()]
    assert {path.stat().st_mode & 0o777 for path in kept} == {0o600}
    assert "secret" not in repr(connection)


def test_an_answer_that_comes_after_disconnecting_leaves_nothing_behind(monkeypatch):
    connection = _saved(monkeypatch)
    connections.remove(connection)
    snapshots.forget(connection)

    snapshots.keep(connection, _sent(shared.grove(monkeypatch)), 2000.0)
    snapshots.lost(connection, "refused", 2001.0)

    assert not connection.folder.exists()


def test_a_newer_grove_may_say_more_of_anything_it_holds(monkeypatch):
    sent = _sent(shared.grove(monkeypatch))

    def with_more(value):
        if isinstance(value, dict):
            named = {k: with_more(v) for k, v in value.items()}
            return named if value is sent["kinds"] else named | {"ripeness": "new"}
        return [with_more(v) for v in value] if isinstance(value, list) else value

    assert from_json.grove(with_more(sent)).blocks == from_json.grove(sent).blocks


def test_an_older_answer_never_replaces_a_newer_one(monkeypatch):
    connection = _saved(monkeypatch, heard=1000.0)
    snapshots.lost(connection, "no longer paired", 1020.0)

    snapshots.keep(connection, _sent(shared.grove(monkeypatch, ())), 1010.0)

    (remote,) = snapshots.read(1021.0)
    assert (remote.problem, remote.heard) == ("no longer paired", 1000.0)
    assert len(remote.grove.blocks) == 2


def test_a_follower_from_before_connecting_again_writes_nothing(monkeypatch):
    before = _saved(monkeypatch, heard=1000.0)
    connections.save(before.url, before.name, "another secret")

    snapshots.lost(before, "no longer paired", 1010.0)

    assert snapshots.read(1011.0)[0].problem == ""


def test_writers_at_once_always_leave_a_whole_grove(monkeypatch):
    connection = _saved(monkeypatch, heard=1000.0)
    small, large = (_sent(shared.grove(monkeypatch, g)) for g in ((), shared.garden()))
    with ThreadPoolExecutor(8) as pool:
        kept = [
            pool.submit(snapshots.keep, connection, small if n % 2 else large, 1000.0 + n)
            for n in range(80)
        ]
        for each in kept:
            each.result()
            assert len(snapshots.read(1000.0)) == 1


def test_what_a_stand_says_leaves_the_file_with_the_cookies_untouched(monkeypatch):
    connection = _saved(monkeypatch)
    kept = store.folder() / "connected.json"
    was = kept.stat()

    snapshots.keep(connection, _sent(shared.grove(monkeypatch)), 1001.0)
    snapshots.lost(connection, "refused", 1002.0)
    stale = dataclasses.replace(connection, cookie="old")
    snapshots.keep(stale, _sent(shared.grove(monkeypatch)), 1003.0)

    assert (kept.stat().st_ino, kept.stat().st_mtime_ns) == (was.st_ino, was.st_mtime_ns)
    assert snapshots.read(1002.0)[0].problem == "refused"


def test_a_load_whose_tree_ids_couldnt_be_saved_leaves_the_last_copy_until_one_can(monkeypatch):
    def refused(*_args):
        raise sqlite3.OperationalError("database is locked")

    connection, there = _saved(monkeypatch), shared.grove(monkeypatch)
    snapshots.keep(connection, _sent(tree_ids.identified(there)), 1001.0)
    before = snapshots.read(1001.0)[0].grove
    assert all(tree.uid for block in before.blocks for tree in block.trees)

    with monkeypatch.context() as failing:
        failing.setattr(tree_ids, "_record", refused)
        unsaved = _sent(tree_ids.identified(there))
    with pytest.raises(ValueError, match="which tree is which"):
        snapshots.keep(connection, unsaved, 1002.0)
    assert snapshots.read(1002.0)[0].grove == before

    snapshots.keep(connection, _sent(tree_ids.identified(there)), 1003.0)
    (after,) = snapshots.read(1003.0)
    assert (after.problem, after.grove) == ("", before)
