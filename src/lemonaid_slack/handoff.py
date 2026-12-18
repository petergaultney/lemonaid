"""`lemonaid slack signin --print`: sign in to Slack in a window whose web data is kept in memory
only, and hand the session to the caller instead of saving it, to pipe to another host's
`lemonaid slack import`. That host gets a Slack session of its own; this Mac keeps none of it.
"""

import os
import subprocess
import sys
from collections import abc
from pathlib import Path

from . import session


def keep(fd: int) -> abc.Callable[[session.Session], None]:
    """A window's `keep` that writes the session to *fd*, a pipe to the `sign_in` that started it."""

    def send(found: session.Session) -> None:
        with os.fdopen(fd, "w") as pipe:
            pipe.write(session.encode(found))

    return send


def sign_in(window: Path, workspace: str) -> str:
    """The session the window signed in to, as JSON, or "" if it closed without one.

    The window's own output goes to stderr, so stdout carries only the session.
    """
    read, write = os.pipe()
    with subprocess.Popen(
        [str(window), workspace, "--hand-off", str(write)], pass_fds=(write,), stdout=sys.stderr
    ):
        os.close(write)
        with os.fdopen(read) as pipe:
            return pipe.read()
