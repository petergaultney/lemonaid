from lemonaid.brief import archive, lemon
from lemonaid.config import Config
from lemonaid.inbox import db
from lemonaid.launch.end import tree
from lemonaid.launch.restart import state

from . import shared


def _family():
    lead, _ = shared.lemon("lead", "blocked", channel="claude:lead", session="s-lead")
    child, _ = shared.lemon("child", channel="claude:child", parent=lead, session="s-child")
    grandchild, _ = shared.lemon("grand", "done", channel="claude:grand", session="s-child")
    shared.link(child, lead)
    shared.link(grandchild, child)
    return lead, child, grandchild


def _exited(channel: str) -> None:
    gone = {"pid": 999999, "parent": 1, "tty": "ttys099", "started": "", "executable": "claude"}
    state.write("native-" + state.key(channel) + ".json", {"identity": gone})


def test_a_tree_ends_deepest_first_and_a_lemon_alone_ends_by_itself():
    lead, child, grandchild = _family()

    with db.connect() as conn:
        whole = tree.members(conn, ["claude:lead"], with_trees=True)
        alone = tree.members(conn, ["claude:lead"], with_trees=False)

    assert [m.lemon_id for m in whole] == [grandchild, child, lead]
    assert [(m.channel, m.status, m.session) for m in whole] == [
        ("claude:grand", "done", "s-child"),
        ("claude:child", "none", "s-child"),
        ("claude:lead", "blocked", "s-lead"),
    ]
    assert [m.lemon_id for m in alone] == [lead]


def test_only_sessions_no_other_live_lemon_shares_are_tossed():
    _family()
    shared.lemon("stranger", channel="claude:stranger", session="s-lead")

    with db.connect() as conn:
        assert tree.sessions(conn, tree.members(conn, ["claude:lead"], True)) == ["s-child"]
        assert tree.sessions(conn, tree.members(conn, ["claude:grand"], True)) == []


def test_ending_is_forced_past_its_status_and_live_children():
    lead, child, _ = _family()
    _exited("claude:lead")

    with db.connect() as conn:
        [member] = tree.members(conn, ["claude:lead"], with_trees=False)
        said = tree.end(conn, Config(), member, "user").said
        moved = lemon.brief_of(conn, lead)
        live = tree.live_children(conn, lead)

    assert said == f"{lead}: ended"
    assert moved is not None and archive.is_archived(moved)
    assert live == [child]


def test_a_status_changed_since_the_confirm_is_not_ended():
    lead, _, _ = _family()

    with db.connect() as conn:
        [member] = tree.members(conn, ["claude:lead"], with_trees=False)
        ended = tree.end(conn, Config(), member._replace(status="done"), "user")

    assert not ended.ok
    assert ended.said == f"{lead}: not ended: {lead}'s Status is blocked, not done"


def test_an_ended_lemon_does_not_hide_its_live_children():
    lead, child, grandchild = _family()
    _exited("claude:child")

    with db.connect() as conn:
        [middle] = tree.members(conn, ["claude:child"], with_trees=False)
        assert tree.end(conn, Config(), middle, "user").ok
        whole = tree.members(conn, ["claude:lead"], with_trees=True)

    assert [m.lemon_id for m in whole] == [grandchild, lead]
