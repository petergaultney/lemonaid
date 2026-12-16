"""What has to be true before `lemonaid bootstrap` changes anything."""

import json
import re
import shutil
import subprocess
from collections import abc

FOLLOW_SINCE = (3, 6)  # the first tmux that can keep the inbox beside you in every window


def _signed_in() -> bool:
    done = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True)
    try:
        return json.loads(done.stdout).get("loggedIn") is True
    except (json.JSONDecodeError, AttributeError):
        return False


def tmux_version(printed: str) -> tuple[int, int]:
    """The version in what `tmux -V` printed, such as `tmux 3.6a`; a build with none is new."""
    found = re.search(r"(\d+)\.(\d+)", printed)
    return (int(found[1]), int(found[2])) if found else (99, 0)


def problems(
    which: abc.Callable[[str], str | None] = shutil.which,
    signed_in: abc.Callable[[], bool] = _signed_in,
) -> abc.Iterator[str]:
    if not which("tmux"):
        yield "tmux is not installed. On macOS: brew install tmux"
    if not which("lemonaid"):
        yield "lemonaid is not on your PATH, so its hooks could not run"
    if not which("claude"):
        yield "Claude Code is not installed: https://code.claude.com/docs"
    elif not signed_in():
        yield "Claude Code is not signed in. Run `claude` once, sign in, and quit"
