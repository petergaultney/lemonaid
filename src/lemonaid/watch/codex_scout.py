"""A Codex lemon's scout: `lemonaid watch --self --codex-thread --push`, in the scout host, while its thread runs.

It queues each batch into the thread with `codex queue` instead of exiting with it, so the
lemon never rearms a watcher. `codex_waiter` registers it; it holds the same lock as any
unified watcher.
"""

import subprocess
import time
from collections import abc

from .. import slots
from ..harness.codex import channels, outside, processes
from ..inbox import db
from ..launch.restart import process
from ..log import get_logger
from ..messages import codex_steer
from . import (
    batch_text,
    codex_events,
    codex_waiter,
    delivery,
    process_exit,
    push_scout,
    scout_roster,
    wait_state,
)
from .harness_scout import HarnessScout, Reach, Status

_log = get_logger("watch.codex_scout")
_NEXT = "queues the next batch into this Codex thread"
_ALIVE_EVERY = 30.0


def thread_alive(thread: str) -> bool:
    """False only when no Codex process, the shared daemon included, runs *thread*."""
    open_threads = processes.open_threads(codex_events.LISTED_WITHIN)
    return open_threads is None or thread in open_threads


def _follow(thread: str) -> tuple[processes.Running | None, abc.Callable[[], bool] | None]:
    """The process running *thread*, and whether it has exited since.

    The listing may be two seconds old, so once its pid is watched, a process that took the
    pid since counts as the owner having exited.
    """
    owner = processes.owner(thread, codex_events.LISTED_WITHIN)
    exited = process_exit.watch(owner.pid) if owner else None
    if owner is None or exited is None or exited():
        return owner, exited

    try:
        found = process.inspect(owner.pid)
    except (OSError, subprocess.SubprocessError) as error:
        _log.warning("could not confirm Codex process %d: %s", owner.pid, error)
        return owner, None  # listed every `_ALIVE_EVERY` seconds instead

    return owner, exited if found and found.started == owner.started else lambda: True


def liveness(thread: str) -> tuple[abc.Callable[[], bool], tuple[int, ...]]:
    """A cheap `thread_alive` for a loop, and the pid whose exit should wake the loop.

    Without kqueue it lists processes every `_ALIVE_EVERY` seconds, as it does once its
    process is gone. The first check comes that long after the start, leaving a starting
    session time to report itself.
    """
    owner, exited = _follow(thread)
    checked, alive = time.monotonic(), True

    def still() -> bool:
        nonlocal owner, exited, checked, alive
        if exited is not None and exited():
            exited, checked = None, float("-inf")
        if time.monotonic() - checked >= _ALIVE_EVERY:
            checked = time.monotonic()
            if owner is None or exited is None or processes.switched(owner):
                owner, exited = _follow(thread)
                alive = owner is not None or thread_alive(thread)
        return alive

    return still, (owner.pid,) if owner else ()


def _pause(seconds: float) -> None:
    with slots.yielded():
        time.sleep(seconds)


def _hand_over(
    thread: str, text: str, mail: bool, queue: delivery.Deliver
) -> abc.Callable[[], None] | None:
    """*queue* *text*, or with mail in it, steer it into the running turn. A steer returns
    the wait for that turn to read it or for its text to be queued (`codex_steer`), which
    the batch runs before claiming its mail."""
    if not mail:
        queue(text)
        return None

    steered = codex_steer.steer(thread, text, queue)
    return None if steered is None else lambda: codex_steer.wait(steered, queue, _pause)


def to_thread(thread: str, rearm: str = "") -> delivery.Deliver:
    """Each batch into *thread*, ending with *rearm* for a one-shot watcher the lemon
    rearms, else saying the scout delivers the next one."""
    queue = codex_events.queue_text(thread, "lemonaid watch", lambda text: text)

    def deliver(message: str) -> abc.Callable[[], None] | None:
        if not thread_alive(thread):
            raise delivery.Failed(f"no live Codex process owns Codex thread {thread}")

        text = batch_text.compose(message, "" if rearm else _NEXT, rearm)
        return _hand_over(thread, text, delivery.has_mail(message), queue)

    return deliver


def status_line(thread: str) -> str:
    return (
        f"Codex thread {thread}: batches are queued into it with `codex queue`"
        if thread_alive(thread)
        else f"Codex thread {thread}: no Codex process has it open; batches wait for its next session"
    )


def ensure_for(thread: str, lemon_id: str) -> bool:
    """Whether a scout pushes into *thread* for the lemon, starting one if none runs."""
    return codex_waiter.ensure(channels.channel(thread), thread, lemon_id) and push_scout.running(
        lemon_id
    )


def start(channel: str, thread: str, lemon_id: str) -> int:
    if why := codex_waiter.attempt(channel, thread, lemon_id):
        print(f"not started: {why}")
        return 2

    print("push scout running" if push_scout.running(lemon_id) else "watcher running")
    return 0


def _reach(registration: scout_roster.Registration) -> Reach | str:
    thread = registration.thread
    if problem := outside.refusal(thread) or codex_events.setup_problem(
        codex_events.executable(thread)
    ):
        return problem

    alive, pids = liveness(thread)
    return Reach(to_thread(thread), alive, f"codex-{thread}", ((), pids))


def _start(thread: str, lemon_id: str, cwd: str) -> int:
    return start(channels.channel(thread), thread, lemon_id)


def _ensure(thread: str, lemon_id: str, cwd: str) -> bool:
    return codex_waiter.ensure(channels.channel(thread), thread, lemon_id)


def _at_start(thread: str, lemon_id: str) -> bool:
    return ensure_for(thread, lemon_id)


def _at_stop(thread: str, lemon_id: str, cwd: str, grace: float) -> bool:
    return bool(thread) and ensure_for(thread, lemon_id)


def _subscribed(row: db.Notification, lemon_id: str) -> bool:
    if thread := channels.thread(row.channel):
        codex_waiter.ensure(row.channel, thread, lemon_id)
    return wait_state.is_armed(lemon_id)


def _status(thread: str, lemon_id: str) -> Status:
    return Status(status_line(thread))


SCOUT = HarnessScout(
    "codex",
    "Run `lemonaid watch --self --push` with escalated permissions, which starts "
    "lemonaid's push scout and returns; only if it prints `not started`, start "
    "`lemonaid watch --self --codex-thread` as an escalated exec_command session and rearm it "
    "after each batch.",
    _reach,
    _start,
    ensure=_ensure,
    at_start=_at_start,
    at_stop=_at_stop,
    subscribed=_subscribed,
    status=_status,
    mail_by_service=True,
    needs_waiter=False,
    reaches_at_once=True,
    retries=True,
)
