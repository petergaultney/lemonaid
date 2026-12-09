"""Which lemon each tmux pane holds, from the inbox rows that record the pane."""

import time
import typing as ty

from lemonaid.brief import attached, identity, store
from lemonaid.front_end.tmux import pane_lemons
from lemonaid.inbox import db, emoji, ended

_SERVER = 1794836709
_SOCKET = "/tmp/tmux-501/default"
_PANE = ("%7", str(_SERVER))


def _row(
    channel: str,
    pane: object = ("%7", _SERVER),
    heard: float = 1.0,
    socket: object = _SOCKET,
    **metadata: ty.Any,
) -> db.Notification:
    return db.Notification(
        id=0,
        channel=channel,
        message="",
        metadata={
            "tmux_pane_identity": list(pane) if isinstance(pane, tuple) else pane,
            "tmux_socket": socket,
        }
        | metadata,
        created_at=heard,
    )


def _names(
    rows: list[db.Notification], briefs: dict[str, str]
) -> dict[pane_lemons.PaneIdentity, str]:
    """`by_pane`, with each pane's lemon reduced to its name."""
    lemons = pane_lemons.by_pane(rows, briefs, {}, {_SOCKET})
    return {pane: lemon.name for pane, lemon in lemons.items()}


def test_a_lemon_with_a_brief_names_its_pane_by_pane_id_and_start_time_as_strings():
    names = _names([_row("claude:a")], {"claude:a": "CoverFun.tab-labels"})

    assert names == {_PANE: "CoverFun"}


def test_a_lemon_with_no_brief_or_an_unnamed_brief_gives_its_pane_no_lemon():
    rows = [_row("claude:a"), _row("claude:b", ("%8", _SERVER))]

    assert (
        pane_lemons.by_pane(rows, {"claude:b": "tab-labels"}, {"claude:a": "🦊"}, {_SOCKET}) == {}
    )


def test_a_pane_holds_its_lemons_name_slug_model_and_emoji():
    rows = [_row("claude:a", model="claude-opus-5-5")]

    assert pane_lemons.by_pane(
        rows, {"claude:a": "CoverFun.tab-labels"}, {"claude:a": "🦊"}, {_SOCKET}
    ) == {_PANE: pane_lemons.Lemon("CoverFun", "tab-labels", "claude-opus-5-5", "🦊")}


def test_a_lemon_with_no_model_or_emoji_has_them_empty():
    rows = [_row("claude:a"), _row("claude:b", ("%8", _SERVER), model=["not", "a", "string"])]
    briefs = {"claude:a": "CoverFun.one", "claude:b": "SkullHen.two"}

    assert pane_lemons.by_pane(rows, briefs, {}, {_SOCKET}) == {
        _PANE: pane_lemons.Lemon("CoverFun", "one", "", ""),
        ("%8", str(_SERVER)): pane_lemons.Lemon("SkullHen", "two", "", ""),
    }


def test_a_row_with_no_pane_identity_is_left_out():
    briefs = {"claude:a": "CoverFun.tab-labels"}

    assert _names([_row("claude:a", None)], briefs) == {}
    assert _names([_row("claude:a", ["%7"])], briefs) == {}
    assert _names([_row("claude:a", ["%7", str(_SERVER)])], briefs) == {}


def test_a_row_from_another_server_or_with_no_socket_is_left_out():
    """Two servers started in the same second each have a pane %7 at the same start time."""
    rows = [_row("claude:a", heard=1.0), _row("claude:b", heard=2.0, socket="/tmp/other")]
    briefs = {"claude:a": "CoverFun.one", "claude:b": "SkullHen.two"}

    assert _names(rows, briefs) == {_PANE: "CoverFun"}
    assert _names([_row("claude:a", tmux_socket=None)], briefs) == {}


def test_the_same_pane_id_on_two_servers_is_two_panes():
    rows = [_row("claude:a"), _row("claude:b", ("%7", _SERVER + 1))]
    briefs = {"claude:a": "CoverFun.one", "claude:b": "SkullHen.two"}

    assert _names(rows, briefs) == {
        _PANE: "CoverFun",
        ("%7", str(_SERVER + 1)): "SkullHen",
    }


def test_the_row_heard_from_last_decides_a_pane_even_with_no_brief():
    older = _row("claude:old", heard=1.0)
    briefs = {"claude:old": "CoverFun.one"}

    assert _names([older, _row("claude:new", heard=2.0)], briefs) == {}
    assert _names(
        [older, _row("claude:new", heard=2.0)], briefs | {"claude:new": "SkullHen.two"}
    ) == {_PANE: "SkullHen"}


def test_a_row_whose_socket_is_not_text_is_left_out_and_others_are_kept():
    rows = [_row("claude:a"), _row("claude:b", ("%8", _SERVER), socket=["not", "a", "path"])]
    briefs = {"claude:a": "CoverFun.one", "claude:b": "SkullHen.two"}

    assert _names(rows, briefs) == {_PANE: "CoverFun"}


def test_a_turn_in_progress_counts_as_heard_from():
    in_a_turn = db.Notification(
        id=0,
        channel="claude:old",
        message="",
        metadata={"tmux_pane_identity": ["%7", _SERVER], "tmux_socket": _SOCKET},
        created_at=1.0,
        turn_at=3.0,
    )
    briefs = {"claude:old": "CoverFun.one", "claude:new": "SkullHen.two"}

    assert _names([_row("claude:new", heard=2.0), in_a_turn], briefs) == {_PANE: "CoverFun"}


def test_an_exited_or_ended_session_is_left_out():
    briefs = {"claude:a": "CoverFun.one", "claude:b": "SkullHen.two"}
    exited = _row("claude:a", heard=2.0, exited_at=5.0)
    crashed = _row("claude:a", heard=2.0, ended=ended.record(ended.CRASHED, "watcher"))

    assert _names([exited], briefs) == {}
    assert _names([crashed], briefs) == {}
    assert _names([crashed, _row("claude:b", heard=1.0)], briefs) == {_PANE: "SkullHen"}


def _recorded(channel: str, pane: str, source: str = "tmux", socket: object = _SOCKET) -> int:
    """An inbox row with its pane recorded as a hook records it."""
    with db.connect() as conn:
        return db.add(
            conn,
            channel,
            "",
            metadata={"tmux_pane_identity": [pane, _SERVER], "tmux_socket": socket},
            switch_source=source,
        ).id


def _lemon(
    lemon_id: str, channel: str, pane: str, source: str = "tmux", socket: str = _SOCKET
) -> int:
    """An inbox row with its pane recorded as a hook records it, and a brief attached."""
    path = store.briefs_dir() / f"{lemon_id.split('.')[0]}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# x\n\nBrief-ID: {lemon_id}\n")
    row_id = _recorded(channel, pane, source, socket)
    with db.connect() as conn:
        identity.ensure(conn, path)
        attached.attach(conn, channel, path)
    return row_id


def test_read_finds_lemons_in_the_inbox_database():
    _lemon("CoverFun.tab-labels", "claude:a", "%7")
    with db.connect() as conn:
        db.record_model(conn, "claude:a", "anthropic", "claude-opus-5-5")
        emoji.set_emoji(conn, "claude:a", "🦊")

    assert pane_lemons.read(_SOCKET) == {
        _PANE: pane_lemons.Lemon("CoverFun", "tab-labels", "claude-opus-5-5", "🦊")
    }


def test_read_gives_a_lemon_with_no_brief_no_entry():
    _recorded("claude:a", "%7")

    assert pane_lemons.read(_SOCKET) == {}


def test_read_includes_a_snoozed_tmux_lemon_and_no_other_terminals():
    snoozed = _lemon("CoverFun.tab-labels", "claude:a", "%7")
    elsewhere = _lemon("SkullHen.other", "claude:b", "%8", source="wezterm")
    with db.connect() as conn:
        db.snooze(conn, snoozed, time.time() + 3600)
        db.snooze(conn, elsewhere, time.time() + 3600)

    assert {pane: lemon.name for pane, lemon in pane_lemons.read(_SOCKET).items()} == {
        _PANE: "CoverFun"
    }


def test_read_finds_only_the_lemons_on_its_servers_socket():
    _lemon("CoverFun.tab-labels", "claude:a", "%7")
    _lemon("SkullHen.other", "claude:b", "%7", socket="/tmp/other")  # heard from later

    assert {pane: lemon.name for pane, lemon in pane_lemons.read(_SOCKET).items()} == {
        _PANE: "CoverFun"
    }
    assert {pane: lemon.name for pane, lemon in pane_lemons.read("/tmp/other").items()} == {
        _PANE: "SkullHen"
    }


def test_read_finds_a_lemon_whose_socket_is_spelled_through_a_symlink(tmp_path):
    (tmp_path / "private").mkdir()
    (tmp_path / "tmp").symlink_to(tmp_path / "private")
    _lemon("CoverFun.tab-labels", "claude:a", "%7", socket=str(tmp_path / "private" / "s"))

    assert {
        p: lemon.name for p, lemon in pane_lemons.read(str(tmp_path / "tmp" / "s")).items()
    } == {_PANE: "CoverFun"}


def test_read_with_no_socket_finds_no_lemons():
    _lemon("CoverFun.tab-labels", "claude:a", "%7")

    assert pane_lemons.read("") == {}


def test_read_skips_a_row_whose_socket_is_not_text():
    _lemon("CoverFun.tab-labels", "claude:a", "%7")
    _recorded("claude:b", "%8", socket=["not", "a", "path"])

    assert {pane: lemon.name for pane, lemon in pane_lemons.read(_SOCKET).items()} == {
        _PANE: "CoverFun"
    }


def test_read_gives_no_lemons_when_the_database_cannot_be_read(tmp_path):
    not_a_database = tmp_path / "notes.db"
    not_a_database.write_text("this is not a SQLite database, only text " * 40)

    assert pane_lemons.read(_SOCKET, not_a_database) == {}
