import subprocess
import time

import pytest

from lemonaid.bookmark import alive, cli, marks
from lemonaid.front_end import tmux
from lemonaid.front_end.tmux import recorded_pane
from lemonaid.inbox import db, ended


def _mark(capsys, *argv: str) -> dict:
    args = cli.argparse.Namespace(label="", remove=None, list=False, json=True)
    for each in argv:
        if each == "--remove":
            args.remove = ""
        elif args.remove == "":
            args.remove = each
        else:
            args.label = each
    cli._cmd_mark(args)
    return cli.json.loads(capsys.readouterr().out)


def _row(channel: str) -> db.Notification:
    with db.connect() as conn:
        found = db.get_by_channel(conn, channel, unread_only=False)
    assert found is not None
    return found


def _sweep() -> list[str]:
    with db.connect() as conn:
        return alive.sweep(conn, by="test")


def test_a_marked_pane_is_a_read_bookmark_that_stays_while_its_pane_lives(server, inside, capsys):
    made = _mark(capsys, "deploy logs")

    found = _row(made["channel"])
    assert marks.is_bookmark(found.channel)
    assert (found.name, found.status, found.switch_source) == ("deploy logs", "read", "tmux")
    assert _sweep() == []
    assert _row(made["channel"]).status == "read"


def test_marking_the_same_pane_again_renames_its_one_bookmark(server, inside, capsys):
    first = _mark(capsys, "logs")
    second = _mark(capsys, "deploy logs")

    assert first["channel"] == second["channel"]
    assert _row(first["channel"]).name == "deploy logs"


def test_closing_its_pane_archives_the_bookmark_and_not_its_neighbor(server, inside, capsys):
    kept = _mark(capsys, "kept")
    pane = subprocess.check_output(
        [*server, "split-window", "-d", "-P", "-F", "#{pane_id}"], text=True
    ).strip()
    inside(pane)
    closed = _mark(capsys, "closed")

    subprocess.run([*server, "kill-pane", "-t", pane], check=True)

    assert _sweep() == [closed["channel"]]
    gone = _row(closed["channel"])
    assert gone.status == "archived"
    assert ended.cause(gone.metadata) == ended.PANE_CLOSED
    assert _row(kept["channel"]).status == "read"


def _stop(server: list[str]) -> None:
    """Kill *server* and wait until it has exited: `kill-server` returns first, and a
    query in between gets "server exited unexpectedly", which a sweep can't judge."""
    subprocess.run([*server, "kill-server"], check=True)
    deadline = time.monotonic() + 5
    while not tmux.server.gone(
        subprocess.run([*server, "list-sessions"], capture_output=True, text=True).stderr
    ):
        assert time.monotonic() < deadline, "the tmux server never exited"
        time.sleep(0.01)


@pytest.mark.parametrize("restart", [False, True])
def test_a_stopped_or_restarted_server_archives_its_bookmarks(server, inside, capsys, restart):
    made = _mark(capsys, "logs")

    _stop(server)
    if restart:  # at once, so the new server's first pane may share the old one's identity
        subprocess.run([*server, "-f", "/dev/null", "new-session", "-d", "-s", "logs"], check=True)

    assert _sweep() == [made["channel"]]


def test_an_unreachable_tmux_keeps_the_bookmark(server, inside, capsys, monkeypatch):
    made = _mark(capsys, "logs")
    monkeypatch.setattr(recorded_pane, "_server", lambda socket: None)

    assert _sweep() == []
    assert _row(made["channel"]).status == "read"


def test_remove_by_name_or_from_the_pane_itself(server, inside, capsys):
    made = _mark(capsys, "logs")
    assert _mark(capsys, "--remove", "logs")["channel"] == made["channel"]
    assert _row(made["channel"]).status == "archived"

    again = _mark(capsys, "logs")
    assert _mark(capsys, "--remove")["channel"] == again["channel"]


def test_marking_outside_a_terminal_lemonaid_knows_is_refused(monkeypatch, capsys):
    for name in ("TMUX", "TMUX_PANE", "CMUX_SURFACE_ID", "WEZTERM_PANE"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(SystemExit):
        _mark(capsys, "logs")
    assert "tmux pane or a cmux surface" in capsys.readouterr().err
