"""The label client keeps every window's label option current on a private tmux server."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from lemonaid.brief import attached, identity, store
from lemonaid.front_end.tmux import label_client, label_session, window_labels
from lemonaid.inbox import db

from . import shared

pytestmark = pytest.mark.skipif(not shutil.which("tmux"), reason="needs tmux")


@pytest.fixture
def server():
    with shared.server() as found:
        yield found


def _label(tmux, target: str, option: str = window_labels.LABEL) -> str:
    return tmux("show-options", "-wqv", "-t", target, option)


def test_windows_are_labelled_and_relabelled_as_they_change(server):
    socket, tmux = server
    stop = threading.Event()
    outcome: list[str] = []
    client = threading.Thread(target=lambda: outcome.append(label_client.run(socket, stop)))
    client.start()
    try:
        shared.until(lambda: "sleep" in _label(tmux, "work:0"))  # once the shell has exec'd it
        assert "tmp" in _label(tmux, "work:0") and _label(
            tmux, "work:0", window_labels.CURRENT_LABEL
        )

        tmux("new-window", "-t", "work", "-c", "/usr", "sleep", "600")
        shared.until(lambda: "usr" in _label(tmux, "work:1"))

        assert window_labels.SUBSCRIPTION and label_client.SESSION in tmux(
            "list-sessions", "-F", "#{session_name}"
        )
        assert "work" not in tmux("list-clients", "-F", "#{session_name}")
    finally:
        stop.set()
        client.join(10)
    assert outcome == ["stopped"]


def test_windows_are_labelled_while_the_helper_pane_is_still_writing(server, monkeypatch):
    socket, tmux = server
    monkeypatch.setattr(label_client, "_NOTICE", "lemonaid " * 1500)  # still echoing as it attaches
    stop = threading.Event()
    client = threading.Thread(target=lambda: label_client.run(socket, stop))
    client.start()
    try:
        shared.until(lambda: _label(tmux, "work:0"))
    finally:
        stop.set()
        client.join(10)


def test_the_client_reports_its_server_gone(server):
    socket, tmux = server
    outcome: list[str] = []
    client = threading.Thread(
        target=lambda: outcome.append(label_client.run(socket, threading.Event()))
    )
    client.start()
    shared.until(lambda: _label(tmux, "work:0"))

    tmux("kill-server")

    client.join(10)
    assert outcome == ["gone"]


def test_a_listing_queued_behind_label_writes_still_reaches_relabelling(server, monkeypatch):
    socket, _ = server
    session = label_session.Session(label_client._attach(socket, None))
    listings: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(session, "listed", lambda kind, lines: listings.append((kind, lines)))
    serving = threading.Thread(target=label_client._serve, args=(session,), daemon=True)
    serving.start()
    shared.until(lambda: session.listing)  # attached, and its own first listing is out
    session.relabel(["@0\t\t/tmp\tsleep\t1\t%0\t1\t\t"])  # two option writes for the window
    session.listing.clear()
    session.ask("windows")
    session.send("detach-client")
    serving.join(10)

    assert not serving.is_alive()
    session.process.wait(5)

    _, (kind, queued) = listings  # the client's own first listing, then the queued one
    assert kind == "windows" and any(line.startswith("@0\t") for line in queued)


def test_a_stale_registration_never_starts_a_server():
    with tempfile.TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:  # short: socket paths
        socket = Path(directory) / "gone.sock"

        assert label_client.run(str(socket), threading.Event()) == "gone"
        assert not socket.exists()


def test_stopping_removes_the_helper_session(server):
    socket, tmux = server
    stop = threading.Event()
    client = threading.Thread(target=lambda: label_client.run(socket, stop))
    client.start()
    shared.until(lambda: _label(tmux, "work:0"))

    stop.set()
    client.join(10)

    assert tmux("list-sessions", "-F", "#{session_name}") == "work"


def _harness_window(tmux, directory: Path, harness: str) -> tuple[str, list[str | int]]:
    """Open a window whose pane runs a stand-in for *harness*: (its target, its pane identity
    as a hook records it).

    The stand-in is a Python script named for the harness, run as a child of the pane's
    shell, where `named_processes` makes the label find it.
    """
    script = directory / harness
    script.write_text("import time\ntime.sleep(600)\n")
    target = tmux(
        *(
            "new-window",
            "-d",
            "-t",
            "work",
            "-c",
            "/tmp",
            "-P",
            "-F",
            "#{session_name}:#{window_index}",
        ),
        f"{sys.executable} {script}; :",
    )
    pane, started, pid = tmux(
        "display-message", "-p", "-t", target, "#{pane_id} #{start_time} #{pane_pid}"
    ).split()
    shared.until(lambda: subprocess.run(["pgrep", "-P", pid], capture_output=True).returncode == 0)
    return target, [pane, int(started)]


def _configure(harness: str, lemon_label: str) -> None:
    Path(os.environ["LEMONAID_CONFIG"]).write_text(
        f'[tmux-window]\nnamed_processes = ["{harness}"]\nlemon_label = "{lemon_label}"\n'
    )


def _record(channel: str, pane: list[str | int], socket: str, model: str = "") -> None:
    with db.connect() as conn:
        metadata = {"tmux_pane_identity": pane, "tmux_socket": socket}
        db.add(conn, channel, "", metadata=metadata, switch_source="tmux")
        if model:
            db.record_model(conn, channel, "anthropic", model)


def _attach_brief(channel: str, lemon_id: str) -> None:
    path = store.briefs_dir() / f"{lemon_id.split('.')[0]}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# x\n\nBrief-ID: {lemon_id}\n")
    with db.connect() as conn:
        identity.ensure(conn, path)
        attached.attach(conn, channel, path)


def _client(socket: str) -> tuple[threading.Event, threading.Thread]:
    stop = threading.Event()
    client = threading.Thread(target=lambda: label_client.run(socket, stop))
    client.start()
    return stop, client


def test_a_lemons_window_is_labelled_from_the_template(server, tmp_path):
    socket, tmux = server
    _configure("codex", "🍋 {name} ({model_short})")
    target, pane = _harness_window(tmux, tmp_path, "codex")
    _record("codex:a", pane, socket, model="claude-opus-5-5")
    _attach_brief("codex:a", "CoverFun.tab-labels")
    stop, client = _client(socket)
    try:
        shared.until(lambda: _label(tmux, target, window_labels.LEMON))  # set after the labels

        assert "🍋 CoverFun (Opus 5.5)" in _label(tmux, target)
        assert "codex" not in _label(tmux, target)
        assert "CoverFun" in _label(tmux, target, window_labels.CURRENT_LABEL)
        assert "CoverFun" not in _label(tmux, "work:0")
        assert _label(tmux, target, window_labels.LEMON) == "CoverFun"
        assert _label(tmux, "work:0", window_labels.LEMON) == ""
    finally:
        stop.set()
        client.join(10)


def test_a_lemons_window_keeps_its_usual_label_with_no_template(server, tmp_path):
    socket, tmux = server
    _configure("codex", "")
    target, pane = _harness_window(tmux, tmp_path, "codex")
    _record("codex:a", pane, socket)
    _attach_brief("codex:a", "CoverFun.tab-labels")
    stop, client = _client(socket)
    try:
        shared.until(lambda: "codex" in _label(tmux, target))
        tmux("select-window", "-t", target)  # a switch lists nothing with no template
        time.sleep(1.5)  # longer than tmux takes to report a change

        assert "codex" in _label(tmux, target) and "CoverFun" not in _label(tmux, target)
        assert _label(tmux, target, window_labels.LEMON) == ""
    finally:
        stop.set()
        client.join(10)


def test_a_lemon_with_no_brief_keeps_its_usual_label_and_others_are_still_labelled(
    server, tmp_path
):
    socket, tmux = server
    _configure("claude", "🍋 {name}")
    briefless, briefless_pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:a", briefless_pane, socket)
    named, named_pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:b", named_pane, socket)
    _attach_brief("claude:b", "SkullHen.other")
    stop, client = _client(socket)
    try:
        shared.until(lambda: _label(tmux, named, window_labels.LEMON))  # set after the labels

        assert "SkullHen" in _label(tmux, named)
        assert "claude" in _label(tmux, briefless) and "🍋" not in _label(tmux, briefless)
        assert _label(tmux, briefless, window_labels.LEMON) == ""
        assert _label(tmux, named, window_labels.LEMON) == "SkullHen"
        assert client.is_alive()
    finally:
        stop.set()
        client.join(10)


def test_a_brief_attached_to_a_labelled_window_shows_at_the_next_window_switch(server, tmp_path):
    socket, tmux = server
    _configure("claude", "🍋 {name}")
    target, pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:a", pane, socket)
    stop, client = _client(socket)
    try:
        shared.until(lambda: "claude" in _label(tmux, target))
        time.sleep(1.5)  # until tmux has reported the changes of the client's own start

        _attach_brief("claude:a", "CoverFun.tab-labels")
        time.sleep(1.5)  # nothing about the pane changed, so tmux reports nothing
        assert "CoverFun" not in _label(tmux, target)

        assert _label(tmux, target, window_labels.LEMON) == ""

        tmux("select-window", "-t", target)
        shared.until(lambda: _label(tmux, target, window_labels.LEMON) == "CoverFun")
        assert "🍋 CoverFun" in _label(tmux, target)
    finally:
        stop.set()
        client.join(10)


def test_an_edited_template_relabels_at_the_next_listing(server, tmp_path):
    socket, tmux = server
    _configure("claude", "🍋 {name}")
    target, pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:a", pane, socket)
    _attach_brief("claude:a", "CoverFun.tab-labels")
    stop, client = _client(socket)
    try:
        shared.until(lambda: "🍋 CoverFun" in _label(tmux, target))

        _configure("claude", "{name} on {harness}")
        tmux("select-window", "-t", target)
        shared.until(lambda: "CoverFun on claude" in _label(tmux, target))
    finally:
        stop.set()
        client.join(10)


def test_a_detached_brief_clears_the_lemon_with_its_label_at_the_next_window_switch(
    server, tmp_path
):
    socket, tmux = server
    _configure("claude", "🍋 {name}")
    target, pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:a", pane, socket)
    _attach_brief("claude:a", "CoverFun.tab-labels")
    stop, client = _client(socket)
    try:
        shared.until(lambda: _label(tmux, target, window_labels.LEMON) == "CoverFun")

        with db.connect() as conn:
            attached.detach(conn, "claude:a")
        tmux("select-window", "-t", target)
        shared.until(
            lambda: "claude" in _label(tmux, target) and "🍋" not in _label(tmux, target)
        )  # the mark is unset before the labels change

        assert _label(tmux, target, window_labels.LEMON) == ""
    finally:
        stop.set()
        client.join(10)


def test_a_lemon_set_by_an_earlier_client_is_cleared_once_its_window_has_no_lemon(server):
    socket, tmux = server
    _configure("claude", "")
    tmux("set-option", "-w", "-t", "work:0", window_labels.LEMON, "CoverFun")
    stop, client = _client(socket)
    try:
        shared.until(lambda: _label(tmux, "work:0"))  # the mark is unset before the labels

        assert _label(tmux, "work:0", window_labels.LEMON) == ""
    finally:
        stop.set()
        client.join(10)


def test_a_lemon_whose_template_comes_out_blank_is_not_marked(server, tmp_path):
    socket, tmux = server
    _configure("claude", "{emoji}")
    target, pane = _harness_window(tmux, tmp_path, "claude")
    _record("claude:a", pane, socket)
    _attach_brief("claude:a", "CoverFun.tab-labels")
    tmux("set-option", "-w", "-t", target, window_labels.LEMON, "stale")
    stop, client = _client(socket)
    try:
        shared.until(lambda: "claude" in _label(tmux, target))  # the mark is unset first

        assert _label(tmux, target, window_labels.LEMON) == ""
    finally:
        stop.set()
        client.join(10)
