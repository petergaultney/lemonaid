import contextlib
import shutil
import tempfile
import time
from pathlib import Path

import pytest

from lemonaid.launch.restart import pane, process


@pytest.fixture
def server(tmp_path):
    if not shutil.which("tmux"):
        pytest.skip("tmux unavailable")
    directory = tempfile.TemporaryDirectory(prefix="restart-", dir="/tmp")
    socket = str(Path(directory.name) / "tmux")
    try:
        pane.run(
            socket,
            "-f",
            "/dev/null",
            "new-session",
            "-d",
            "-s",
            "test",
            "-c",
            str(tmp_path),
            "exec sleep 30",
        )
        tty = pane.run(socket, "display-message", "-p", "-t", "test:0", "#{pane_tty}")
        found = pane.locate(socket, tty)
        deadline = time.monotonic() + 5
        while (running := process.inspect(found.pid)) is None or running.executable != "sleep":
            if time.monotonic() > deadline:  # the shell tmux starts it in never exec'd sleep
                pytest.fail(f"pane {found.pane} (pid {found.pid}) still runs {running}")
            time.sleep(0.05)
        yield found
    finally:
        with contextlib.suppress(ValueError):
            pane.run(socket, "kill-server")
        directory.cleanup()
