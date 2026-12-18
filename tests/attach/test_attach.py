"""`lemonaid attach` from a terminal of its own, against a private tmux server and stand-in lemons."""

import contextlib
import datetime
import os
import select
import signal
import subprocess
import time
from collections import abc

import pytest

from lemonaid.front_end.tmux import attach, scratch
from lemonaid.front_end.tmux.bootstrap import changes, keys, pair, record, starting
from lemonaid.inbox import db, ended
from tests.restore.tmux_world import (
    WHERE,
    World,
    alive,
    channel,
    crash,
    lemonaid,
    restore_all,
    tmux,
    wait,
    world,  # noqa: F401
)


class _Terminal:
    """A command on a pty of its own, and what it printed so far."""

    def __init__(self, *argv: str) -> None:
        self.printed = ""
        self._fd, theirs = os.openpty()
        self._process = subprocess.Popen(
            argv,
            stdin=theirs,
            stdout=theirs,
            stderr=theirs,
            env={**os.environ, "TERM": "xterm-256color"},
        )
        os.close(theirs)

    def read(self) -> str:
        with contextlib.suppress(OSError):  # Linux's answer once the command has exited
            while select.select([self._fd], [], [], 0)[0] and (some := os.read(self._fd, 65536)):
                self.printed += some.decode(errors="replace")
        return self.printed

    def says(self, text: str) -> None:
        wait(f"{text!r}", lambda: text in self.read(), show=self.read)

    def type(self, text: str) -> None:
        os.write(self._fd, text.encode())

    def close(self) -> None:
        self._process.kill()
        os.close(self._fd)  # before waiting: on macOS its exit waits for the pty to be read
        self._process.wait()


@contextlib.contextmanager
def _terminal(*argv: str) -> abc.Iterator[_Terminal]:
    terminal = _Terminal(*argv)
    try:
        yield terminal
    finally:
        terminal.close()


def _stop_tmux() -> None:
    server = int(tmux("display-message", "-p", "#{pid}"))
    tmux("kill-server")
    wait("tmux to exit", lambda: not alive(server))
    # A new session asked of a server still exiting fails.


def _attach() -> contextlib.AbstractContextManager[_Terminal]:
    return _terminal("lemonaid", "attach")


def _shown(terminal: _Terminal) -> str:
    """The window the terminal's tmux client shows, once it is attached."""

    def client() -> str:
        terminal.read()  # a client whose terminal nobody reads stops
        listed = subprocess.run(
            ["tmux", "list-clients", "-F", "#{session_name}:#{window_index}"],
            capture_output=True,
            text=True,
        )
        return listed.stdout.strip()

    return wait("a client to attach", client, show=terminal.read)


def test_a_closed_terminal_comes_back_to_the_session_it_was_in(world: World) -> None:  # noqa: F811
    for session in ("one", "two", "three", "_lma_grove_popup"):
        tmux("new-session", "-d", "-s", session)
    for session in ("two", "_lma_grove_popup"):
        with _terminal("tmux", "attach-session", "-t", f"={session}") as terminal:
            assert _shown(terminal).startswith(f"{session}:")
        wait("it to detach", lambda: not tmux("list-clients"))
        time.sleep(1.1)  # tmux dates an attach to the second

    with _attach() as terminal:
        assert _shown(terminal).startswith("two:")
        assert "stopped" not in terminal.read()


def test_lemons_lost_with_tmux_are_restored_once_agreed_to(world: World) -> None:  # noqa: F811
    crash(world)

    with _attach() as terminal:
        terminal.says("4 lemons stopped when tmux did")
        terminal.type("\n")

        assert _shown(terminal) == WHERE["C"]  # the last one heard from
    wait("every lemon to be back", lambda: all(world.running(name) for name in WHERE))


def test_lemons_are_offered_when_a_new_tmux_was_started_first(world: World) -> None:  # noqa: F811
    crash(world)
    tmux("new-session", "-d", "-s", "fresh")

    with _attach() as terminal:
        terminal.says("4 lemons stopped when tmux did")
        terminal.type("n\n")

        assert _shown(terminal).startswith("fresh:")
    assert not any(world.running(name) for name in WHERE)


def test_only_the_lemons_it_names_are_restored(world: World) -> None:  # noqa: F811
    crash(world)
    with db.connect() as conn:
        db.restore_failed(conn, channel("A"), "it would not start")
    tmux("new-session", "-d", "-s", "fresh")

    with _attach() as terminal:
        terminal.says("3 lemons stopped when tmux did")
        terminal.type("y\n")

        assert _shown(terminal) == WHERE["C"]
    wait("B to be back", lambda: world.running("B"))
    assert not world.running("A")


def test_a_lemon_that_stays_down_does_not_open_the_window_now_in_its_place(
    world: World,  # noqa: F811
) -> None:
    crash(world)
    with db.connect() as conn:
        conn.execute(
            "UPDATE notifications SET metadata = json_remove(metadata, '$.cwd') WHERE channel = ?",
            (channel("C"),),
        )
        conn.commit()
    tmux("new-session", "-d", "-s", "side")
    tmux("new-window", "-t", "side:3")

    with _attach() as terminal:
        terminal.says("4 lemons stopped when tmux did: side")
        terminal.type("y\n")

        assert _shown(terminal).startswith("work:")


def test_a_window_is_opened_only_for_a_lemon_whose_process_is_in_it(
    world: World,  # noqa: F811
) -> None:
    crash(world)
    restore_all(world)
    everyone = [channel(name) for name in ("C", "B", "A")]
    assert attach._lemon_window(everyone) == f"={WHERE['C']}"

    stopped = world.running("C")
    assert stopped
    os.kill(stopped["pid"], signal.SIGKILL)  # its window stays open, at its shell
    wait("C to stop", lambda: not world.running("C"))
    with db.connect() as conn:
        db.archive_channel(conn, channel("C"), "dismissed", cause=ended.DISMISSED, by="user")

    assert attach._lemon_window(everyone) == f"={WHERE['B']}"


def test_declining_with_no_tmux_starts_none(world: World) -> None:  # noqa: F811
    crash(world)

    with _attach() as terminal:
        terminal.says("4 lemons stopped when tmux did")
        terminal.type("n\n")
        terminal.says("Nothing was started")

    assert subprocess.run(["tmux", "list-sessions"], capture_output=True).returncode != 0


def test_with_nothing_to_come_back_to_it_names_bootstrap(world: World) -> None:  # noqa: F811
    done = lemonaid("attach")

    assert done.returncode == 1
    assert "lemonaid bootstrap" in done.stderr


def test_nothing_is_offered_once_every_lemon_is_back(world: World) -> None:  # noqa: F811
    crash(world)
    restore_all(world)

    with _attach() as terminal:
        _shown(terminal)
        assert "stopped when tmux did" not in terminal.read()


def test_the_inbox_and_its_key_come_back_on_a_new_server(world: World) -> None:  # noqa: F811
    tmux("new-session", "-d", "-s", "old")
    assert changes.bind_key()
    scratch.set_follow_enabled(True)
    before = record.load().keys
    _stop_tmux()
    tmux("new-session", "-d", "-s", "new", "-x", "160", "-y", "48")

    with _attach() as terminal:
        _shown(terminal)

    assert keys.opens_inbox(keys.bound_to("l", tmux("list-keys", "-T", "prefix")))
    assert scratch.marked_pane()
    assert record.load().keys.keys() == {record.server()} != before.keys()


@pytest.mark.parametrize("stopped", [True, False])
def test_a_key_bootstrap_never_set_is_left_alone(world: World, stopped: bool) -> None:  # noqa: F811
    tmux("new-session", "-d", "-s", "old")
    if stopped:
        changes.bind_key()
        list(changes.reverse())
    _stop_tmux()
    tmux("new-session", "-d", "-s", "new")

    with _attach() as terminal:
        _shown(terminal)

    assert keys.bound_to("l", tmux("list-keys", "-T", "prefix")) == "last-window"


def test_the_mouse_comes_back_with_the_starter_even_when_the_key_was_taken(
    world: World,  # noqa: F811
) -> None:
    crash(world)
    with db.connect() as conn:
        brief = starting.write_brief(conn, pair.HQ, datetime.date(2026, 12, 17), "")
    assert lemonaid("brief", "attach", "--channel", channel("C"), str(brief)).returncode == 0
    tmux("new-session", "-d", "-s", "fresh")
    tmux("bind-key", "l", "display-message", "mine")
    replaced = f"{record.socket_of(record.server())}\t1"
    record.save(record.Record(mouse={pair.HQ.slug: replaced}))

    changes.renew()
    assert record.load().mouse == {pair.HQ.slug: replaced}  # nothing to set it on yet

    with _attach() as terminal:
        terminal.says("4 lemons stopped when tmux did")
        terminal.type("y\n")
        _shown(terminal)

    assert tmux("show-options", "-t", "=side:", "mouse") == "mouse on"
    assert not tmux("show-options", "-t", "=work:", "mouse")
    assert "mine" in keys.bound_to("l", tmux("list-keys", "-T", "prefix"))
    assert record.load().mouse == {pair.HQ.slug: record.server()}
