from lemonaid import groups
from lemonaid.brief import archive, lemon
from lemonaid.config import load_config
from lemonaid.grove.layout import state
from lemonaid.grove.source import blocks, live
from lemonaid.grove.window import data, edits
from lemonaid.inbox import db
from lemonaid.launch.restart import state as restart_state
from lemonaid.places import toss_forced
from tests.grove.shared import block, plot_data, stream_saved, tree
from tests.grove.shared import lemon as grove_lemon
from tests.launch.end import shared


def _grove(monkeypatch):
    """A lead with a child, both on tree s, whose harnesses have exited."""
    lead, _ = shared.lemon("lead", "blocked", channel="claude:lead", session="s-lead")
    child, _ = shared.lemon("child", channel="claude:child", parent=lead, session="s-child")
    shared.link(child, lead)
    gone = {"pid": 999999, "parent": 1, "tty": "ttys099", "started": "", "executable": "claude"}
    for channel in ("claude:lead", "claude:child"):
        restart_state.write("native-" + restart_state.key(channel) + ".json", {"identity": gone})
    with db.connect() as conn:
        groups.store.create(conn, "a")
    s = tree("s", grove_lemon("claude:lead"), grove_lemon("claude:child"))
    monkeypatch.setattr(blocks, "blocks", lambda *_args, **_kw: (block("a", "1", s),))
    state.save({"version": state.VERSION} | stream_saved({"a": plot_data(2, 2, 60, 14)}))
    live.fresh(load_config(), None)
    return data.load(load_config()), lead, child


def _place(
    session: str, reasons: tuple[str, ...] = ("s-child (/w): 2 commits not in origin/main",)
) -> toss_forced.Preview:
    shown = {
        "key": session,
        "refusal": "",
        "reasons": list(reasons),
        "warnings": [],
        "released": ["feat/x"],
        "session": session,
        "closing": ["@1"],
        "directories": ["/w/feat/x"],
        "panes": ["@1 %1"],
    }
    return toss_forced.Preview(shown, None, {})


def test_the_confirm_lists_the_tree_and_what_a_plain_toss_would_refuse(monkeypatch):
    grove, lead, child = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))

    one = edits.info(grove, load_config(), "end", "1", "s", "claude:lead")
    whole = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")

    assert one["what"].startswith("End 1 lemon, and toss 1 place? You can try to bring each lemon")
    assert one["lines"] == [
        f"{lead} (Status blocked; its live children stay: {child})",
        "s-lead: closes s-lead, releases feat/x",
        "  a plain toss would refuse: s-child (/w): 2 commits not in origin/main",
    ]
    assert whole["what"] == (
        "End 2 lemons, and toss 2 places? You can try to bring each lemon and its place back with"
        " lemonaid lemon resume <lemon> --recreate. That won't restore work lost when a place is"
        " removed, such as what is flagged below."
    )
    assert whole["lines"] == [
        f"{child} (Status none)",
        f"{lead} (Status blocked)",
        "s-child: closes s-child, releases feat/x",
        "  a plain toss would refuse: s-child (/w): 2 commits not in origin/main",
        "s-lead: closes s-lead, releases feat/x",
        "  a plain toss would refuse: s-child (/w): 2 commits not in origin/main",
    ]


def test_confirming_ends_each_lemon_and_forces_each_toss(monkeypatch):
    grove, lead, child = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))
    tossed = []
    monkeypatch.setattr(
        toss_forced,
        "toss",
        lambda _config, place: tossed.append((place.shown["key"], place.shown["released"])) or "",
    )
    confirm = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")["confirm"]

    stale = edits.make(grove, load_config(), "end_tree", "1", "s", "claude:child", confirm, None)
    said = edits.make(grove, load_config(), "end_tree", "1", "s", "claude:lead", confirm, None)

    assert stale.startswith("What it would end changed since you confirmed")
    assert said == f"{child}: ended; {lead}: ended; s-child: tossed; s-lead: tossed"
    assert tossed == [("s-child", ["feat/x"]), ("s-lead", ["feat/x"])]
    with db.connect() as conn:
        assert all(archive.is_archived(lemon.brief_of(conn, i)) for i in (lead, child))


def test_a_place_whose_lemon_did_not_end_is_not_tossed(monkeypatch):
    grove, lead, child = _grove(monkeypatch)
    (restart_state.root() / ("native-" + restart_state.key("claude:lead") + ".json")).unlink()
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))
    tossed = []
    monkeypatch.setattr(
        toss_forced, "toss", lambda _config, place: tossed.append(place.shown["key"]) or ""
    )
    confirm = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")["confirm"]

    said = edits.make(grove, load_config(), "end_tree", "1", "s", "claude:lead", confirm, None)

    assert said.startswith(f"{child}: ended; {lead}: not ended: ")
    assert said.endswith("; s-child: tossed; s-lead: not tossed: a lemon in it is still live")
    assert tossed == ["s-child"]


def test_more_to_lose_than_the_confirm_showed_asks_again(monkeypatch):
    grove, _, _ = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))
    confirm = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")["confirm"]
    dirtier = lambda _config, key: _place(key, ("feat/x (/w): 3 dirty",))  # noqa: E731
    monkeypatch.setattr(toss_forced, "preview", dirtier)

    said = edits.make(grove, load_config(), "end_tree", "1", "s", "claude:lead", confirm, None)

    assert said.startswith("What it would end changed since you confirmed")


def test_a_lemon_arriving_during_one_toss_keeps_the_next_place(monkeypatch):
    grove, lead, child = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))
    tossed = []

    def toss(_config, place):
        tossed.append(place.shown["key"])
        with db.connect() as conn:
            db.add(conn, "claude:late", "", metadata={"tmux_session": "s-lead"})
        return ""

    monkeypatch.setattr(toss_forced, "toss", toss)
    confirm = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")["confirm"]

    said = edits.make(grove, load_config(), "end_tree", "1", "s", "claude:lead", confirm, None)

    assert said.endswith("; s-child: tossed; s-lead: not tossed: a lemon in it is still live")
    assert tossed == ["s-child"]


def test_the_confirm_warns_of_lost_work_even_with_nothing_flagged(monkeypatch):
    grove, _lead, _child = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key, ()))

    whole = edits.info(grove, load_config(), "end_tree", "1", "s", "claude:lead")

    assert whole["what"].endswith("That won't restore work lost when a place is removed.")


def test_ending_a_lemon_that_shares_its_session_tosses_nothing(monkeypatch):
    grove, _lead, _child = _grove(monkeypatch)
    monkeypatch.setattr(toss_forced, "preview", lambda _config, key: _place(key))
    with db.connect() as conn:
        db.add(conn, "claude:other", "", metadata={"tmux_session": "s-lead"})

    one = edits.info(grove, load_config(), "end", "1", "s", "claude:lead")

    assert one["what"] == (
        "End 1 lemon? You can try to bring it back with lemonaid lemon resume <lemon> --recreate."
    )
