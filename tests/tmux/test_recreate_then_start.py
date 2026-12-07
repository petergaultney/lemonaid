"""A session `lemon resume --recreate` makes, and the lemon `start` resumes in it, on a real
tmux server with `base-index 1`."""

import dataclasses
import shutil
import subprocess
import tempfile
import time
from collections import abc
from pathlib import Path

import pytest

from lemonaid import launch_config
from lemonaid.config import Config, TmuxSessionConfig
from lemonaid.inbox import db
from lemonaid.messages import autoresume_tmux
from lemonaid.restore import launch


@pytest.fixture
def socket(monkeypatch) -> abc.Iterator[str]:
    """A private tmux server with `base-index 1`, whose panes run /bin/sh."""
    if not shutil.which("tmux"):
        pytest.skip("tmux is not installed")

    short = Path(tempfile.mkdtemp(prefix="lma-rs-", dir="/tmp"))  # sockets need a short path
    path = str(short / "s")
    conf = short / "tmux.conf"
    conf.write_text("set -g default-shell /bin/sh\nset -g base-index 1\n")
    monkeypatch.setenv("SHELL", "/bin/sh")
    subprocess.run(
        ["tmux", "-S", path, "-f", str(conf), "new-session", "-d", "-s", "keep"], check=True
    )
    yield path
    subprocess.run(["tmux", "-S", path, "kill-server"], capture_output=True)
    shutil.rmtree(short, ignore_errors=True)


def _windows(socket: str) -> list[str]:
    shown = subprocess.run(
        ["tmux", "-S", socket, "list-windows", "-t", "=feat-x", "-F", "#{window_index}"],
        capture_output=True,
        text=True,
        check=True,
    )
    return shown.stdout.split()


def _running(socket: str, index: str, command: str) -> str:
    """What window *index* of feat-x runs, once that is *command*: on its way there, a shell's
    startup may run others (`locale`, say)."""
    shown = ""
    for _ in range(50):
        shown = subprocess.run(
            [
                "tmux",
                "-S",
                socket,
                "display-message",
                "-p",
                "-t",
                f"=feat-x:{index}",
                "#{pane_current_command}",
            ],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if shown == command:
            return shown
        time.sleep(0.1)
    return shown


def _shape(lines: tuple[str, ...], lemon_window: int) -> TmuxSessionConfig:
    return TmuxSessionConfig(
        shapes={"work": launch_config.Shape(lines, lemon_window)},
        launch=launch_config.Settings(shape="work"),
    )


@pytest.mark.parametrize(
    ("layout", "windows", "lemon"),
    [
        (TmuxSessionConfig(templates={"default": ["claude"]}), ["1"], "1"),
        (_shape(("", ""), 0), ["1", "2"], "1"),
        (_shape(("", ""), 1), ["1", "2"], "2"),
        (TmuxSessionConfig(), ["1", "2"], "2"),  # no layout: a shell, and the lemon beside it
    ],
)
def test_the_lemon_resumes_in_the_layouts_lemon_window(
    socket, tmp_path, monkeypatch, layout, windows, lemon
):
    config = Config(tmux_session=layout)
    row = db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={"tmux_session": "feat-x", "tmux_socket": socket},
        switch_source="tmux",
    )
    monkeypatch.setattr(
        autoresume_tmux.launch,
        "launch",
        lambda row, config, text: launch.Launch(str(tmp_path), "exec sleep 30", {}, True),
    )

    _, why, held = autoresume_tmux.recreate(row, str(tmp_path), config)
    assert why == ""
    assert autoresume_tmux.start(row, config, held=held) == ""

    assert _windows(socket) == windows
    assert _running(socket, lemon, "sleep") == "sleep"


def test_a_start_after_a_refused_one_leaves_the_shell_it_held_alone(socket, tmp_path, monkeypatch):
    """A refused start (a crash-looping lemon, say) leaves the session up, and a person
    runs a command in the shell held for the lemon. A later resume of a lemon recorded in
    the same session opens a window of its own, and the command keeps running."""
    config = Config(tmux_session=_shape(("", ""), 0))
    row = db.Notification(
        id=1,
        channel="claude:abc12345",
        message="",
        metadata={"tmux_session": "feat-x", "tmux_socket": socket},
        switch_source="tmux",
    )
    monkeypatch.setattr(
        autoresume_tmux.launch,
        "launch",
        lambda row, config, text: launch.Launch(str(tmp_path), "exec sleep 30", {}, True),
    )
    _, why, held = autoresume_tmux.recreate(row, str(tmp_path), config)
    assert (why, held != "") == ("", True)
    subprocess.run(
        ["tmux", "-S", socket, "send-keys", "-t", held, "exec tail -f /dev/null", "Enter"],
        check=True,
    )
    assert _running(socket, "1", "tail") == "tail"

    other = dataclasses.replace(row, id=2, channel="claude:def67890")
    assert autoresume_tmux.start(other, config) == ""

    assert _windows(socket) == ["1", "2", "3"]
    assert _running(socket, "1", "tail") == "tail"
    assert _running(socket, "3", "sleep") == "sleep"
