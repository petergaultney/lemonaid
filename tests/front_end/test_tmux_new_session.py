"""Every session lemonaid makes gets the default layout's windows, placed by one rule."""

import subprocess

import pytest

from lemonaid import launch_config
from lemonaid.config import Config, TmuxSessionConfig
from lemonaid.front_end.tmux import new_session, placement, restore, session
from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux
from lemonaid.restore import run

Window = new_session.Window


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (TmuxSessionConfig(), []),
        (TmuxSessionConfig(templates={"default": ["claude", ""]}), [Window(1, "")]),
        (
            TmuxSessionConfig(
                shapes={"work": launch_config.Shape(("editor .", "", ""), 1)},
                launch=launch_config.Settings(shape="work"),
            ),
            [Window(0, "editor ."), Window(2, "")],
        ),
    ],
)
def test_the_others_are_the_default_layouts_windows_but_the_lemons(config, expected):
    assert new_session.others(config) == expected


@pytest.mark.parametrize(
    ("held", "expected"),
    [
        (set(), [0, 2]),  # each in its own slot
        ({1}, [0, 2]),  # the lemon's slot is the one the layout leaves free
        ({0, 1}, [3, 2]),  # a held slot sends its window to the lowest free one
        ({0, 1, 2}, [3, 4]),  # a window settled earlier takes its slot too
    ],
)
def test_a_window_keeps_its_slot_unless_it_is_held(held, expected):
    windows = [Window(0, "editor ."), Window(2, "")]

    settled = new_session.settle(windows, held)

    assert [w.slot for w in settled] == expected
    assert [w.line for w in settled] == ["editor .", ""]


def _spot(name: str, index: int) -> run.Spot:
    at = placement.Spot(name, index, False, index)
    return run.Spot(f"{name}:{index}", "", at)


def test_restore_opens_the_layout_only_in_sessions_it_made_after_every_lemon(monkeypatch):
    order: list[str] = []
    added: list[tuple[str, str, list[Window]]] = []
    monkeypatch.setattr(
        new_session,
        "add",
        lambda name, cwd, windows: (order.append("layout"), added.append((name, cwd, windows))),
    )
    made = {"$1": "/work/earlier"}  # a session an earlier reservation made

    def reserve(spots) -> None:
        order.append("lemons")
        made["$4"] = "/work/made"

    windows = [Window(1, "")]
    reserving = restore.reserve_with_layouts(reserve, made, lambda: windows)

    reserving([(_spot("made", 0), "/work/made", "B"), (_spot("made", 2), "/work/other", "C")])

    assert order == ["lemons", "layout"]
    assert added == [("$4", "/work/made", windows)]


def test_restore_reads_no_layout_when_it_made_no_session():
    reserving = restore.reserve_with_layouts(
        lambda spots: None, {"$1": "/work/earlier"}, lambda: pytest.fail("read the layout")
    )

    reserving([(_spot("kept", 1), "/work/kept", "A")])


def test_restore_records_the_session_it_creates_by_its_tmux_id(monkeypatch):
    monkeypatch.setattr(restore, "_exists", lambda session: False)
    monkeypatch.setattr(restore, "_client_size", lambda: ("200", "50"))
    monkeypatch.setattr(restore, "_first_index", lambda session: 0)
    monkeypatch.setattr(restore, "_output", lambda *argv: ("@7 $4", ""))
    made: dict[str, str] = {}

    assert restore.open_window(_spot("work", 0), "/work/x", {}, made=made) == ("@7", "")
    assert made == {"$4": "/work/x"}


def test_restore_records_no_session_it_only_added_a_window_to(monkeypatch):
    monkeypatch.setattr(restore, "_exists", lambda session: True)
    monkeypatch.setattr(restore, "_output", lambda *argv: ("@8", ""))
    made: dict[str, str] = {}

    assert restore.open_window(_spot("work", 2), "/work/x", {}, made=made) == ("@8", "")
    assert made == {}


@pytest.fixture
def tmux(monkeypatch) -> list[list[str]]:
    """Every tmux command run, against a server with `base-index 1` whose only session,
    `feat-x`, has windows 1 and 2."""
    calls: list[list[str]] = []
    out = {
        "new-session": "@7\n",
        "new-window": "%9\n",
        "show-option": "1\n",
        "list-windows": "1\n2\n",
        "list-panes": "%5\n",
    }

    def run_tmux(args, socket=None, **kwargs):
        calls.append(list(args))
        failed = args[0] == "has-session"
        return subprocess.CompletedProcess(args, int(failed), out.get(args[0], ""), "")

    monkeypatch.setattr(autoresume_tmux.tmux, "run", run_tmux)
    monkeypatch.setattr(new_session.command, "run", run_tmux)
    return calls


def _new_window(index: int, *environment: str) -> list[str]:
    return [
        "new-window",
        "-d",
        "-t",
        f"=feat-x:{index}",
        "-c",
        "/work/x",
        *environment,
        "-P",
        "-F",
        "#{pane_id}",
    ]


def test_adding_to_a_session_moves_a_window_aside_from_a_lemon(tmux):
    new_session.add("=feat-x", "/work/x", [Window(0, "editor ."), Window(2, "")])

    assert [call for call in tmux if call[0] == "new-window"] == [_new_window(4), _new_window(3)]
    assert ["send-keys", "-t", "%9", "editor .", "Enter"] in tmux


def _row() -> db.Notification:
    return db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={"tmux_session": "feat-x", "tmux_socket": "/tmp/work.sock", "tty": "/dev/ttys9"},
        switch_source="tmux",
    )


def _held(tmux: list[list[str]]) -> list[str]:
    """The windows whose pane `recreate` looked up to hold for the lemon."""
    return [call[2] for call in tmux if call[0] == "list-panes"]


def test_a_recreated_session_holds_the_lemon_window_as_a_shell(tmux):
    config = Config(tmux_session=TmuxSessionConfig(templates={"default": ["claude", ""]}))

    done, why, held = autoresume_tmux.recreate(_row(), "/work/x", config)

    assert (done, why, held) == ("recreated tmux session feat-x", "", "%5")
    assert not any(call[0] in ("move-window", "send-keys", "set-option") for call in tmux)
    assert [call for call in tmux if call[0] == "new-window"] == [_new_window(2)]
    assert _held(tmux) == ["=feat-x:1"]


def test_a_recreated_one_window_layout_is_the_held_lemon_window_alone(tmux):
    config = Config(tmux_session=TmuxSessionConfig(templates={"default": ["claude"]}))

    _, _, held = autoresume_tmux.recreate(_row(), "/work/x", config)

    assert held == "%5"
    assert not any(call[0] == "new-window" for call in tmux)
    assert _held(tmux) == ["=feat-x:1"]


def test_a_recreated_session_types_each_layout_line_at_its_position(tmux):
    shape = launch_config.Shape(("editor .", "", "logs"), 1)
    config = Config(
        tmux_session=TmuxSessionConfig(
            shapes={"work": shape}, launch=launch_config.Settings(shape="work")
        )
    )

    autoresume_tmux.recreate(_row(), "/work/x", config)

    assert not any(call[0] == "move-window" for call in tmux)
    assert ["send-keys", "-t", "=feat-x:1", "editor .", "Enter"] in tmux
    assert [call for call in tmux if call[0] == "new-window"] == [_new_window(2), _new_window(3)]
    assert ["send-keys", "-t", "%9", "logs", "Enter"] in tmux
    assert _held(tmux) == ["=feat-x:2"]


def test_without_a_layout_the_recreated_session_is_one_shell(tmux):
    _, _, held = autoresume_tmux.recreate(_row(), "/work/x", Config())

    made = [call for call in tmux if call[0] in ("new-session", "new-window", "send-keys")]
    assert made == [
        ["new-session", "-d", "-s", "feat-x", "-c", "/work/x", "-P", "-F", "#{window_id}"]
    ]
    assert held == ""
    assert _held(tmux) == []


def test_a_created_session_puts_each_window_at_its_position(tmux, monkeypatch):
    monkeypatch.setattr(session.subprocess, "run", lambda *a, **kw: None)

    assert not session.create_session(
        "feat-x",
        ["editor .", "claude", ""],
        "/work/x",
        attach=False,
        environments=[{}, {"LEMONAID_PROMPT": "hi"}],
    )

    assert ["send-keys", "-t", "=feat-x:1", "editor .", "Enter"] in tmux
    assert [call for call in tmux if call[0] == "new-window"] == [
        _new_window(2, "-e", "LEMONAID_PROMPT=hi"),
        _new_window(3),
    ]
    assert ["send-keys", "-t", "%9", "claude", "Enter"] in tmux
