import pytest

from lemonaid.brief import archive, attached, former, identity, store
from lemonaid.config import PlaceRoot
from lemonaid.inbox import db
from lemonaid.places import former_lemons, inbox_cleanup, ownership, target, toss_preview


@pytest.fixture
def doomed(monkeypatch, tmp_path):
    """A toss of a session whose one pane is on /dev/closing; every harness still runs."""
    monkeypatch.setattr(inbox_cleanup.tmux.navigation, "session_ttys", lambda s: {"/dev/closing"})
    monkeypatch.setattr(inbox_cleanup.windows, "ttys", lambda ws: set())
    monkeypatch.setattr(former_lemons.done, "running", lambda row: True)
    place = ownership.Place("feat", PlaceRoot(path=tmp_path, destroy="release {key}"), tmp_path)

    return target.TossTarget("feat", [place], place, {"@1": []}, {}, [])


def _brief(tmp_path, *channels: str, name: str = "work"):
    """A brief attached to each of *channels* in turn, so that only the last holds it."""
    path = store.briefs_dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# work\n")
    with db.connect() as conn:
        for channel in channels:
            tty = "/dev/closing" if channel.startswith("claude:") else "/dev/elsewhere"
            db.add(conn, channel, "", name=channel, metadata={"tty": tty, "tmux_session": "other"})
            attached.attach(conn, channel, path)

    return path


def test_a_running_former_holder_is_named(doomed, tmp_path):
    _brief(tmp_path, "codex:old", "claude:new")

    [found] = former_lemons.find(doomed)

    assert (found.channel, found.session) == ("codex:old", "other")
    assert toss_preview.build(doomed, "", "", force=True).warnings == former_lemons.lines([found])


def test_a_missing_brief_does_not_hide_the_others(doomed, tmp_path):
    _brief(tmp_path, "codex:gone", "claude:gone", name="gone").unlink()
    _brief(tmp_path, "codex:old", "claude:new")

    assert [one.channel for one in former_lemons.find(doomed)] == ["codex:gone", "codex:old"]


def test_the_current_holder_elsewhere_has_no_former_holders(doomed, tmp_path):
    _brief(tmp_path, "claude:new", "codex:old")

    assert former_lemons.find(doomed) == []


def test_one_that_has_exited_is_not_named(monkeypatch, doomed, tmp_path):
    _brief(tmp_path, "codex:old", "claude:new")
    monkeypatch.setattr(former_lemons.done, "running", lambda row: False)

    assert former_lemons.find(doomed) == []


def test_one_that_holds_another_brief_since_is_not_named(doomed, tmp_path):
    _brief(tmp_path, "codex:old", "claude:new")
    other = tmp_path / "other.md"
    other.write_text("# other\n")
    with db.connect() as conn:
        attached.attach(conn, "codex:old", other)

    assert former_lemons.find(doomed) == []


def test_the_record_follows_a_brief_to_the_attic_and_back(tmp_path):
    path = _brief(tmp_path, "codex:old", "claude:new")
    with db.connect() as conn:
        lemon_id = identity.ensure(conn, path)
        moved = archive.archive(conn, path, 0, {"claude:new"}, why="test")
        assert former.of(conn, [str(moved)]) == [("codex:old", str(moved))]

        back = archive.revive(conn, lemon_id, why="test")
        assert former.of(conn, [str(back)]) == [("codex:old", str(back))]
