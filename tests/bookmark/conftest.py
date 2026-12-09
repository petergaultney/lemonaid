import shutil
import subprocess
import tempfile

import pytest


@pytest.fixture
def server():
    """A private tmux server with one session, as the `tmux -S <socket>` command."""
    if not shutil.which("tmux"):
        pytest.skip("tmux is not installed")

    with tempfile.TemporaryDirectory(prefix="lma-mark-", dir="/tmp") as directory:
        command = ["tmux", "-S", f"{directory}/tmux.sock"]
        try:
            subprocess.run(
                [*command, "-f", "/dev/null", "new-session", "-d", "-s", "logs"], check=True
            )
            yield command
        finally:
            subprocess.run([*command, "kill-server"], capture_output=True)


@pytest.fixture
def inside(server, monkeypatch):
    """Run as if in the server's first pane; returns a function that moves to another pane."""

    def enter(pane: str) -> None:
        pid = subprocess.check_output([*server, "display-message", "-p", "#{pid}"], text=True)
        monkeypatch.setenv("TMUX", f"{server[2]},{pid.strip()},0")
        monkeypatch.setenv("TMUX_PANE", pane)
        monkeypatch.delenv("CMUX_SURFACE_ID", raising=False)

    enter(
        subprocess.check_output([*server, "display-message", "-p", "#{pane_id}"], text=True).strip()
    )
    return enter
