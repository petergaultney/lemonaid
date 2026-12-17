"""The token the OpenClaw gateway issued lemonaid's device, kept in lemonaid's state directory.

Several lemonaid processes sign in independently, so a change happens under a lock and a
replacement appears whole.
"""

import contextlib
import fcntl
import os
import tempfile
import typing as ty
from collections import abc
from pathlib import Path

_NAME = "openclaw-device-token"


@contextlib.contextmanager
def _locked(state: Path) -> abc.Iterator[None]:
    state.mkdir(parents=True, exist_ok=True)
    with open(state / f"{_NAME}.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def saved(state: Path) -> str:
    try:
        return (state / _NAME).read_text().strip()
    except FileNotFoundError:
        return ""


def forget(state: Path, rejected: str) -> None:
    """Remove the saved token if it is still *rejected*, not one another process saved since."""
    with _locked(state):
        if saved(state) == rejected:
            (state / _NAME).unlink(missing_ok=True)


def keep(state: Path, hello: dict[str, ty.Any], role: str) -> None:
    auth = hello.get("auth") or {}
    token = auth.get("deviceToken")
    if not isinstance(token, str) or not token or auth.get("role") != role:
        return

    with _locked(state):
        if saved(state) == token:
            return

        fd, temp = tempfile.mkstemp(dir=state, prefix=f".{_NAME}.")  # mode 0600
        with os.fdopen(fd, "w") as out:
            out.write(token)
        os.replace(temp, state / _NAME)
