"""A cancellable thread per subscription. Cursors advance only after batch delivery."""

import dataclasses
import queue
import threading
import time
from pathlib import Path

from .. import slots
from ..log import get_logger
from . import (
    delivery,
    doc_version,
    failure_state,
    notes,
    own_edits,
    pr_detector,
    scout_pollers,
    scout_sources,
    subscriptions,
    turns,
    waits,
)

_log = get_logger("watch.scouts")

_RETRY_SECONDS = 30.0  # after a crash
_SETTLE = (
    5.0  # after a change, poll at the subscription's own interval this much past its quiet period
)


@dataclasses.dataclass
class Pending:
    source: str
    message: str
    owner: "Scout | None" = None
    doc_version: int = 0
    detected: float = dataclasses.field(default_factory=time.time)
    acknowledged: threading.Event = dataclasses.field(default_factory=threading.Event)
    delivered: bool = False
    label: str = ""
    events: int = 1
    comments: bool = False


class Scout:
    def __init__(
        self,
        spec: subscriptions.Subscription,
        root: Path,
        writer: str,
        output: "queue.Queue[Pending]",
        signatures: tuple[str, ...],
        notes: notes.Reader,
        pacing: waits.Waits = waits.TIMERS,
        detected: threading.Event | None = None,
        latest_turn: turns.Turns | None = None,
    ):
        self.spec, self.root, self.writer = spec, root, writer
        self.output, self.signatures, self.notes = output, signatures, notes
        self.pacing, self.detected = (
            pacing,
            detected or threading.Event(),
        )  # detected wakes the batch
        self.latest_turn = latest_turn
        self.slots = (pacing if spec.kind in scout_sources.LOCAL else waits.TIMERS).slots
        self.stopped = threading.Event()
        self.wake = threading.Event()
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self._in_turn, daemon=True)

    def deliver(self, message: str) -> bool:
        version = doc_version.of(Path(self.spec.target[0])) if self.spec.kind == "doc" else 0
        pending = Pending(
            self.spec.source,
            message,
            self,
            version,
            label=delivery.label_of(message),
            events=delivery.events_in(message),
            comments=delivery.has_comments(message),
        )
        self.output.put(pending)
        self.detected.set()
        with slots.yielded():
            while not pending.acknowledged.wait(0.1):
                if self.stopped.is_set():
                    raise delivery.Failed("Batch was not delivered")
        if not pending.delivered:
            raise delivery.Failed("Batch was not delivered")
        return True

    def _mark_ready(self) -> None:
        if not self.ready.is_set():
            self.ready.set()
            self.detected.set()

    def _in_turn(self) -> None:
        with self.slots:
            while not self.stopped.is_set():
                try:
                    self.run()
                    return
                except Exception:  # a dead detector would hold up its lemon's every batch
                    _log.exception("[%s] crashed; starting again soon", self.spec.source)
                finally:
                    self._mark_ready()

                with slots.yielded():
                    self.stopped.wait(_RETRY_SECONDS)

    def run(self) -> None:
        poll = None
        failed = failure_state.path(self.root, self.spec, "error")
        events = self.pacing is not waits.TIMERS
        sources = scout_sources.of(self.spec) if events else scout_sources.Sources([], [])
        unwatch = self.pacing.watch(sources.paths, sources.pids, self.wake, sources.contents)
        stamp: tuple | None = scout_sources.stamp(sources)
        settling = self.spec.quiet + _SETTLE
        active_until = time.monotonic() + (
            settling
            if self.spec.deadline
            or self.spec.kind not in scout_sources.LOCAL
            or scout_sources.changed_within(sources, settling)
            else 0
        )
        # What the first poll finds may have to hold still for the quiet period, so the second
        # poll comes right after it.
        longest = max(self.spec.interval, self.spec.quiet) + 0.05
        try:
            while not self.stopped.is_set():
                try:
                    if poll is None:
                        poll = scout_pollers.open_poller(
                            self.spec,
                            self.root,
                            self.writer,
                            self.deliver,
                            self.signatures,
                            self.notes,
                            self.latest_turn,
                        )
                        if wake_with := getattr(poll, "wake_with", None):
                            wake_with(self.wake)  # a watch source's plugin wakes it
                    result = poll()
                    failure_state.clear(failed)
                    if result is pr_detector.FINISHED:
                        return
                except delivery.Failed:
                    break
                except (OSError, ValueError, RuntimeError) as error:
                    _log.exception("Subscription failed: %s", self.spec.target)
                    if not self.stopped.is_set():
                        try:
                            failure_state.report(
                                failed, f"Subscription failed: {error}", self.deliver
                            )
                        except delivery.Failed:
                            break
                self._mark_ready()
                if (
                    events
                    and self.spec.kind == "briefs"
                    and (current := scout_sources.of(self.spec)) != sources
                ):
                    # a child linked or unlinked, or a watched lemon added
                    unwatch_old, sources, stamp = unwatch, current, None
                    unwatch = self.pacing.watch(
                        sources.paths, sources.pids, self.wake, sources.contents
                    )
                    unwatch_old()
                if (latest := scout_sources.stamp(sources)) != stamp:
                    stamp, active_until = latest, time.monotonic() + settling
                busy = time.monotonic() < active_until
                with slots.yielded():
                    woken = self.wake.wait(
                        min(
                            longest,
                            waits.sleep_for(self.pacing, max(0.05, self.spec.interval), busy),
                        )
                    )
                longest = float("inf")
                if woken:
                    active_until = time.monotonic() + settling
                self.wake.clear()
        finally:
            unwatch()
            if close := getattr(poll, "close", None):
                close()
            if self.spec.kind == "doc" and self.spec.edits and self.writer:
                own_edits.unregister(own_edits.root(), self.writer, Path(self.spec.target[0]))

    def stop(self) -> None:
        self.stopped.set()
        self.wake.set()
