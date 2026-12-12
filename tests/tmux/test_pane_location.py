"""Where a pane is, as a hook records it, on a real private server."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from lemonaid.front_end.tmux import relocation


@pytest.fixture
def server():
    if not shutil.which("tmux"):
        pytest.skip("tmux is not installed")
    socket = str(Path(tempfile.mkdtemp(prefix="lma-loc-", dir="/tmp")) / "s")
    subprocess.run(
        ["tmux", "-S", socket, "-f", "/dev/null", "new-session", "-d", "-s", "work", "/bin/sh"],
        check=True,
    )
    yield socket
    subprocess.run(["tmux", "-S", socket, "kill-server"], check=False)


def test_a_pane_s_location_names_the_server_it_is_on(server):
    tty = subprocess.run(
        ["tmux", "-S", server, "display-message", "-p", "-t", "work:", "#{pane_tty}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    found = relocation.pane_location(server, tty)

    assert (found["tty"], found["tmux_session"]) == (tty, "work")
    assert Path(found["tmux_socket"]).resolve() == Path(server).resolve()
