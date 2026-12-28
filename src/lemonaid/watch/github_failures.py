"""What a scout does after a failed GitHub read: wait out a shared pause, or back off.

A lemon hears about an outage once, covering all its GitHub subscriptions, and only once
reads have failed for the debounce period with none succeeding; until then a read that
succeeds ends the outage, so a short one wakes nobody. A rate-limit pause counts as an
outage, which the first read after it ends unannounced, since its notice says when it ends.

An outage a lemon was told about ends, with a second notice, at its first successful read
once the whole machine has gone `_CALM` seconds without a dropped connection (github_drops).
A connection that recovers and drops again sooner is one outage.

Only a subscription that would wake its lemon for more than a merge or close reports an
outage (`reports`), since a lemon that only links to PRs has nothing to do about one.

A lemon's scouts run in parallel, so one takes the teller's lock before delivering a notice
and holds it until the record says so; the system releases it if the scout dies. The record
has a lock of its own, never held during a delivery: a scout waiting on it could not finish
the poll that lets the batch, and so that delivery, go out. Every failure backs off, doubling from the
subscription's interval up to `_MAX_DELAY` with jitter, or waits out the pause.

The debounce counts only time the computer is awake, and a sleep starts it over. After a
sleep, reads fail until the shared PR poller catches up, and a laptop that wakes briefly
all night would otherwise add those failures up to an outage nobody could act on. So the
outage record holds two clock readings taken when the outage began:

- `since`, the wall clock (`time.time()`), which keeps running while the computer sleeps.
  The notice names it as the time GitHub became unreachable.
- `awake_since`, the monotonic clock (`time.monotonic()`), which every process shares and
  which stops while the computer sleeps (on macOS and Linux).

Without a sleep, both clocks advance by the same amount. When the wall clock has advanced
more than `_SLEEP_TOLERANCE` seconds beyond the monotonic one since the outage began, the
computer slept for the difference, and an outage not yet reported starts over. A
monotonic reading below the record's means the computer restarted, which starts it over
too. Where a platform's monotonic clock runs through sleep, the two never differ, and the
debounce counts time asleep too.
"""

import json
import random
import time
import typing as ty
import uuid
from collections import abc
from pathlib import Path

from . import cursors, failure_state, github_api, github_drops, waiter_lock

_MAX_DELAY = 600.0
# On a measured day of packet loss, some lemon's outage began at least every 32 minutes, each
# after 10 minutes of failures, so no quiet spell between two outages reached 30 minutes.
_CALM = 1800.0
# Seconds the wall clock may run ahead of the monotonic one before it counts as a sleep.
# NTP moves the wall clock by at most 0.5 ms a second: 0.3 s over the default 10 minutes,
# and 30 s only after about 16 hours, so a longer debounce could restart without a sleep.
_SLEEP_TOLERANCE = 30.0


class _Readings(ty.NamedTuple):
    wall: float  # time.time()
    awake: float  # time.monotonic()


def _retry_delay(attempts: int, interval: float) -> float:
    ceiling = min(_MAX_DELAY, interval * 2 ** min(attempts, 20))
    return random.uniform(ceiling / 2, ceiling)


def _outage_path(root: Path) -> Path:
    return root / "failures" / "github-outage.json"


def _clock(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


def _pause_message(pause: github_api.Pause) -> str:
    until = _clock(pause.until)
    if pause.reason == "secondary":
        return f"GitHub's secondary rate limit paused GitHub watches until {until}; they resume on their own"

    return f"The GitHub API quota is used up until {until}; GitHub watches resume on their own then"


def _down_message(since: float, label: str) -> str:
    return (
        f"Cannot reach GitHub for {label} and your other GitHub watches since"
        f" {_clock(since)}; they keep retrying, and say nothing more until the connection"
        f" has held for {_CALM / 60:.0f} minutes"
    )


def _back_message(since: float, drop: github_drops.Drop | None) -> str:
    held = f", with no dropped connection since {_clock(drop.wall)}" if drop else ""
    return (
        f"GitHub is reachable again{held} (the outage began at {_clock(since)}); your GitHub"
        " watches have resumed and report what changed meanwhile"
    )


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _awake_throughout(saved: dict, wall: float, awake: float) -> bool:
    """Whether `saved` began in this boot and the computer has not slept since."""
    if "awake_since" not in saved:
        return False
    awake_for = awake - float(saved["awake_since"])
    slept = wall - float(saved["since"]) - awake_for
    return awake_for >= 0 and slept <= _SLEEP_TOLERANCE


def _assess(saved: dict, wall: float, awake: float, debounce: float) -> tuple[dict, bool]:
    """The outage record after a failed read at `wall` and `awake`, and whether it is due to
    be reported. `saved` is the record so far, or only a new `id`.

    An unreported record from before a sleep, from an earlier boot, or from an older
    lemonaid (no `awake_since`) starts over now, keeping its `id`; a reported
    one is left alone until a read succeeds.
    """
    if not saved.get("delivered") and not _awake_throughout(saved, wall, awake):
        saved = {**saved, "since": wall, "awake_since": awake}
    return saved, (not saved.get("delivered") and awake - float(saved["awake_since"]) >= debounce)


def _report_in(outage: dict, awake: float, debounce: float) -> float | None:
    """Awake seconds until `outage` is due to be reported, or None once it has been (a
    record an older lemonaid reported has no `awake_since`)."""
    if outage.get("delivered"):
        return None
    return float(outage["awake_since"]) + debounce - awake


def _teller(path: Path) -> ty.IO[str] | None:
    """The lock on telling the lemon about its outage, or None while another scout has it.

    Take it under the record's lock: a scout that has just told the lemon updates the record
    before letting go, so whoever takes it next has read that.
    """
    return waiter_lock.acquire(path.with_suffix(".telling"), grace=0)


def _begin(path: Path, debounce: float) -> tuple[dict, ty.IO[str] | None, _Readings]:
    """The lemon's outage, started now if none was, the teller's lock if this scout is the
    one to report it, and the clock readings it was judged by. It reads the clocks under the
    lock, so no scout sees a record begun after its own reading."""
    with waiter_lock.locked(path.with_suffix(".lock")):
        now = _Readings(time.time(), time.monotonic())
        saved, due = _assess(_load(path) or {"id": uuid.uuid4().hex}, now.wall, now.awake, debounce)
        cursors.write_json(path, saved)
        return saved, _teller(path) if due else None, now


def failed(
    root: Path,
    failure: Path,
    label: str,
    deliver: abc.Callable[[str], object],
    interval: float,
    debounce: float,
    *,
    reports: bool = True,
) -> float:
    """Seconds to wait before the next read. `failure` counts this subscription's failures.

    A wait never runs past the outage's report deadline, so a long pause is still reported;
    a read during a pause returns at once without calling GitHub. Callers count the wait on
    `time.monotonic()`, as the deadline is.
    """
    pause = github_api.paused()
    attempts = failure_state.count(failure)
    path = _outage_path(root)
    outage, teller, now = _begin(path, debounce if reports else float("inf"))
    if teller:
        with teller:
            deliver(_pause_message(pause) if pause else _down_message(outage["since"], label))
            with waiter_lock.locked(path.with_suffix(".lock")):
                cursors.write_json(path, {**outage, "delivered": True, "pause": bool(pause)})
    wait = max(interval, pause.until - now.wall) if pause else _retry_delay(attempts, interval)
    report_in = _report_in(outage, now.awake, debounce)
    return min(wait, report_in) if report_in is not None and report_in > 0 else wait


def recovered(root: Path, failure: Path, deliver: abc.Callable[[str], object]) -> None:
    """After a read that succeeded: end the lemon's outage, telling it if it was told of one."""
    failure_state.clear(failure)
    path = _outage_path(root)
    if not path.exists() or github_api.paused():  # a read begun before a pause can still succeed
        return

    drop = github_drops.latest()
    with waiter_lock.locked(path.with_suffix(".lock")):
        saved = _load(path)
        told = saved.get("delivered") and not saved.get("pause")
        if told and github_drops.calm(drop, time.monotonic()) < _CALM:
            return

        if (teller := _teller(path)) is None:  # the lemon is being told of the outage or its end
            return

        if not told:
            failure_state.clear(path)
            teller.close()
            return

    with teller:
        deliver(_back_message(saved["since"], drop))
        with waiter_lock.locked(path.with_suffix(".lock")):
            failure_state.clear(path)
