"""Against a private tmux server, which the process's own tmux commands reach too."""

import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from lemonaid.brief import archive, attached, store
from lemonaid.front_end.tmux import follow, scratch
from lemonaid.front_end.tmux.bootstrap import changes, keys, pair, record, starting, undo
from lemonaid.harness.claude import install_hooks
from lemonaid.hooks import install as hooks_install
from lemonaid.inbox import db

pytestmark = pytest.mark.skipif(not shutil.which("tmux"), reason="needs tmux")

_TODAY = datetime.date(2026, 12, 16)


def _tmux(*args: str) -> str:
    return subprocess.run(
        ["tmux", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """An empty home with a tmux server of its own, running one session called `work`."""
    sockets = Path(tempfile.mkdtemp(prefix="lma-", dir="/tmp"))
    for name in ("TMUX", "TMUX_PANE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TMUX_TMPDIR", str(sockets))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LEMONAID_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("LEMONAID_BRIEFS_DIR", str(tmp_path / "briefs"))
    (tmp_path / "briefs").mkdir()
    settings = tmp_path / ".claude" / "settings.json"
    monkeypatch.setattr(install_hooks, "settings_path", lambda: settings)
    monkeypatch.setattr(hooks_install, "settings_path", lambda harness: settings)
    _tmux("-f", "/dev/null", "new-session", "-d", "-s", "work", "sh")
    yield tmp_path
    subprocess.run(["tmux", "kill-server"], capture_output=True)
    shutil.rmtree(sockets)


def _waiting(session: str) -> tuple[Path, str]:
    """HQ's brief, pending on a window of *session* as `starting.start` leaves it."""
    window = _tmux("new-session", "-d", "-s", session, "-P", "-F", "#{window_id}", "sh")
    with db.connect() as conn:
        brief = starting.write_brief(conn, pair.HQ, _TODAY, "")
        attached.attach_pending(conn, session, "0", brief, [], window)
    record.started(pair.HQ.slug, starting.identity.from_path(brief), record.server())
    return brief, window


def test_a_lemon_not_heard_from_is_found_after_its_session_is_renamed(home: Path) -> None:
    _, window = _waiting("HQ")
    _tmux("rename-session", "-t", "=HQ", "boss")
    _tmux("new-session", "-d", "-s", "HQ", "sh")

    found = starting.latest(pair.HQ)

    assert found is not None
    assert (found.silent_window, found.session) == (window, "boss")


def test_a_lemon_whose_window_closed_can_be_started_again(home: Path) -> None:
    brief, window = _waiting("HQ")
    _tmux("kill-window", "-t", window)

    found = starting.latest(pair.HQ)

    assert found is not None
    assert not found.silent_window
    assert starting.startable(found)

    with db.connect() as conn:
        attached.forget_pending(conn, found.brief)
        assert attached.for_paths(conn, [found.brief]) == []
    assert found.brief == brief.resolve()


def test_undo_changes_nothing_while_a_lemon_has_not_reported_in(home: Path) -> None:
    changes.add_hooks()
    before = install_hooks.settings_path().read_text()
    _, window = _waiting("HQ")

    printed = "\n".join(undo.run())

    assert f"kill-window -t '{window}'" in printed
    assert install_hooks.settings_path().read_text() == before
    assert _tmux("list-sessions", "-F", "#S").split() == ["HQ", "work"]


def test_a_brief_undo_archived_comes_back_with_its_id(home: Path) -> None:
    with db.connect() as conn:
        brief = starting.write_brief(conn, pair.HQ, _TODAY, "")
        lemon_id = starting.identity.from_path(brief)
        record.started(pair.HQ.slug, lemon_id, record.server())
        archive.archive(conn, brief, 0.0, frozenset(), why="test")
    list(undo.run())
    assert not brief.exists()

    found = starting.reopen(pair.HQ)

    assert found is not None
    assert found.lemon_id == lemon_id
    assert found.brief.parent == store.briefs_dir().resolve()
    assert starting.startable(found)


def test_undo_removes_only_hooks_bootstrap_was_first_to_install(home: Path) -> None:
    changes.add_hooks()
    changes.add_hooks()
    list(undo.run())
    assert not changes.has_lemonaid_hooks(install_hooks.load(install_hooks.settings_path()))

    hooks_install.install("claude")
    mine = json.loads(install_hooks.settings_path().read_text())
    changes.add_hooks()
    list(undo.run())
    assert json.loads(install_hooks.settings_path().read_text()) == mine


@pytest.mark.parametrize("before", ["last-window", ""])
def test_undo_gives_the_key_back_what_it_did(home: Path, before: str) -> None:
    if not before:
        _tmux("unbind-key", "l")

    assert changes.bind_key() == "Ctrl-b then l"
    assert changes.bind_key() == "Ctrl-b then l"
    assert keys.opens_inbox(keys._bound_now())

    list(undo.run())
    assert keys._bound_now() == before


def test_a_key_bound_again_since_is_left_alone(home: Path) -> None:
    changes.bind_key()
    _tmux("bind-key", "l", "run-shell", "lemonaid tmux scratch --size 40")

    list(undo.run())

    assert "--size 40" in keys._bound_now()
    assert changes.bind_key() == ""
    assert os.environ["TMUX_TMPDIR"] in record.server()


@pytest.fixture
def other(home: Path):
    """A second tmux server, whose window IDs start again at @0; its socket."""
    socket = f"{os.environ['TMUX_TMPDIR']}/other"
    _tmux("-S", socket, "-f", "/dev/null", "new-session", "-d", "-s", "elsewhere", "sh")
    yield socket
    subprocess.run(["tmux", "-S", socket, "kill-server"], capture_output=True)


def _from(monkeypatch: pytest.MonkeyPatch, socket: str) -> None:
    """Act from inside the server at *socket*, as a pane's TMUX makes a process do."""
    monkeypatch.setenv("TMUX", f"{socket},1,0")


def test_the_printed_commands_reach_only_the_silent_lemons_server(
    home: Path, other: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, window = _waiting("HQ")
    _tmux("-S", other, "new-session", "-d", "-s", "same-id", "sh")
    started_on = record.socket_of(record.server())
    _from(monkeypatch, other)
    assert window in _tmux("list-windows", "-a", "-F", "#{window_id}").split()

    found = starting.latest(pair.HQ)
    assert found is not None
    command = starting.silent_advice(pair.HQ, found).partition("Give up on it:")[2].strip()
    subprocess.run(command, shell=True, check=True)

    assert window in _tmux("list-windows", "-a", "-F", "#{window_id}").split()
    assert window not in _tmux("-S", started_on, "list-windows", "-a", "-F", "#{window_id}").split()


def test_a_repeatable_binding_is_the_users_own(home: Path) -> None:
    _tmux("bind-key", "-r", "l", "last-window")

    assert changes.bind_key() == ""
    list(undo.run())

    assert keys._bound_now() == "-r last-window"


def test_undo_from_another_server_reverses_each_server_bootstrap_changed(
    home: Path, other: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = record.socket_of(record.server())
    changes.bind_key()
    changes.show_inbox("work", can_follow=True)
    _from(monkeypatch, other)
    scratch.set_follow_enabled(True)
    changes.bind_key()
    changes.show_inbox("elsewhere", can_follow=True)

    list(undo.run())

    assert scratch.is_follow_enabled()
    assert keys._bound_now() == "last-window"
    _from(monkeypatch, first)
    assert not scratch.follow_chosen()
    assert _tmux("show-options", "-gv", follow.FOLLOW_OPTION) == "off"
    assert keys._bound_now() == "last-window"


def test_undo_keeps_follow_off_when_the_user_turned_it_off_since(home: Path) -> None:
    changes.show_inbox("work", can_follow=True)
    scratch.set_follow_enabled(False)

    list(undo.run())

    assert scratch.follow_chosen()
    assert not scratch.is_follow_enabled()
