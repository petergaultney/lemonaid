"""Probe the unified waiter without importing the brief or CLI machinery."""

import os
import time
from pathlib import Path

from . import waiter_lock

STALE = 120.0  # seconds a waiter may go without polling before it counts as deaf
_BEAT_EVERY = 60.0


def lock_path(lemon_id: str) -> Path:
    state = Path(os.environ.get("LEMONAID_STATE_DIR") or "~/.local/state/lemonaid").expanduser()
    return state / "cursors" / lemon_id / "wait.lock"


def _beat_path(lemon_id: str) -> Path:
    return lock_path(lemon_id).with_suffix(".beat")


def _taken(lemon_id: str) -> str:
    """Which acquisition of the lock this is: taking it rewrites the file, so its mtime changes."""
    return str(lock_path(lemon_id).stat().st_mtime_ns)


def _beaten(lemon_id: str) -> float | None:
    """When the waiter holding the lock last polled, on the monotonic clock, or None if it
    hasn't said.

    The monotonic clock is shared by every process and stops while the computer sleeps, so a
    waiter that polled just before the computer slept is not silent when it wakes. It starts
    again at boot, so a beat written under an earlier acquisition of the lock doesn't count.
    """
    try:
        reading, taken = _beat_path(lemon_id).read_text().split()
        return float(reading) if taken == _taken(lemon_id) else None
    except (FileNotFoundError, ValueError):
        return None


def beat(lemon_id: str) -> None:
    beaten = _beaten(lemon_id)
    if beaten is not None and 0 <= time.monotonic() - beaten < _BEAT_EVERY:
        return

    _beat_path(lemon_id).write_text(f"{time.monotonic()} {_taken(lemon_id)}\n")


def silent_for(lemon_id: str) -> float:
    """Seconds the computer has been awake since the waiter last polled, counting from when it
    took its lock if it never has.

    Until the waiter's first beat, or for a beat written by an older lemonaid, which holds no
    reading, the files' times count instead.
    """
    beaten = _beaten(lemon_id)
    if beaten is not None:
        return time.monotonic() - beaten

    times = [p.stat().st_mtime for p in (_beat_path(lemon_id), lock_path(lemon_id)) if p.exists()]
    return time.time() - max(times) if times else float("inf")


def deaf(lemon_id: str) -> bool:
    return bool(lemon_id) and waiter_lock.held(lock_path(lemon_id)) and silent_for(lemon_id) > STALE


def is_armed(lemon_id: str, grace: float = 0) -> bool:
    """Whether a waiter holds the lemon's lock and is still polling."""
    deadline = time.monotonic() + grace
    while lemon_id:
        if waiter_lock.held(lock_path(lemon_id)) and silent_for(lemon_id) <= STALE:
            return True
        if time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    return False


def mark_delivering(lemon_id: str) -> None:
    lock_path(lemon_id).with_suffix(".delivering").write_text(lock_path(lemon_id).read_text())


def delivering(lemon_id: str) -> bool:
    try:
        return (
            lock_path(lemon_id).with_suffix(".delivering").read_text()
            == lock_path(lemon_id).read_text()
        )
    except FileNotFoundError:
        return False


def clear_delivery(lemon_id: str) -> None:
    lock_path(lemon_id).with_suffix(".delivering").unlink(missing_ok=True)
