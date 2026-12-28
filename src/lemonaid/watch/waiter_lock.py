"""The lock a waiter holds for as long as it runs, so a second waiter for the same thing refuses to start; and `locked`, for a short read and update of a shared file."""

import contextlib
import fcntl
import os
import pathlib
import sys
import time
import typing as ty
from collections import abc


def lock_holder(lock_path: pathlib.Path) -> str:
    try:
        return lock_path.read_text().strip() or "unknown process"
    except OSError:
        return "unknown process"


def held(lock_path: pathlib.Path) -> bool:
    """Whether a waiter holds the lock. The probe is a shared lock and writes nothing."""
    try:
        f = lock_path.open()
    except FileNotFoundError:
        return False

    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True

        return False


def acquire(lock_path: pathlib.Path, grace: float = 1.0) -> ty.IO[str] | None:
    """The open lock file (held until this process exits), or None if another waiter holds it.

    Retries for `grace` seconds, longer than a `held` probe holds its brief shared lock.
    """
    f = lock_path.open("a+")
    deadline = time.monotonic() + grace
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() < deadline:
                time.sleep(0.05)
                continue

            f.close()
            return None

    f.truncate(0)
    f.write(f"pid {os.getpid()} since {time.strftime('%Y-%m-%d %H:%M:%S')}: {' '.join(sys.argv)}\n")
    f.flush()
    return f


@contextlib.contextmanager
def locked(path: pathlib.Path) -> abc.Iterator[None]:
    """Hold an exclusive lock on `path` (created if missing) across threads and processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield
