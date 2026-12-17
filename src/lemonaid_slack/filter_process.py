"""One running filter program: stream records go to its stdin as JSON lines, each line it
prints becomes a note for its lemon, and what it writes on stderr goes to the plugin's log.

Writing to the program happens on a thread of its own with a bounded queue, so a program that
stops reading drops its own events (and is told so with a gap record, and its lemon with a
note) without holding up anything else the plugin does. Notes are numbered; `notes(after)`
forgets those the lemon has received and returns the rest.
"""

import collections
import contextlib
import json
import logging
import os
import queue
import signal
import subprocess
import threading
import time
import typing as ty
import uuid
from collections import abc

from . import events, filters

_QUEUE = 1000  # records waiting for the program before new ones are dropped
_KEEP = 500  # notes waiting for the lemon before the oldest are dropped
_LINE = 4000  # characters kept of one line the program prints
_STDERR = 10  # lines of stderr quoted when the program exits
_GRACE = 2.0  # seconds a program has to exit once its stdin closes
KILL_GRACE = 0.3  # seconds after SIGTERM before SIGKILL, when the plugin itself is exiting

_log = logging.getLogger("lemonaid_slack.filter")


def _env() -> dict[str, str]:
    """The plugin's environment without what lemonaid gave the plugin alone."""
    private = ("LEMONAID_PLUGIN_CONFIG", "LEMONAID_PLUGIN_STATE")
    return {k: v for k, v in os.environ.items() if k not in private}


class Runner:
    def __init__(self, f: filters.Filter, wanted: abc.Callable[[], None]) -> None:
        self.filter = f
        self.fingerprint = filters.fingerprint(f)
        self.run = uuid.uuid4().hex[:12]
        self._wanted = wanted  # called whenever a note is added
        self._lock = threading.Lock()
        self._notes: collections.deque[tuple[int, str]] = collections.deque()
        self._count = 0
        self._dropped_notes = 0
        self._dropped = 0  # records not queued since the last one that was
        self._stderr: collections.deque[str] = collections.deque(maxlen=_STDERR)
        # each record with how many were dropped just before it, so the gap lands where they were
        self._inbox: queue.Queue[tuple[int, dict] | None] = queue.Queue(maxsize=_QUEUE)
        self.stopping = False
        self._shutdown: threading.Thread | None = None
        self.process = subprocess.Popen(
            f.argv,
            cwd=f.cwd,
            env={**_env(), "LEMONAID_SLACK_FILTER": f.name},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,  # so stop() reaches whatever it starts
        )
        self._threads = [
            threading.Thread(target=target, name=f"slack-filter-{f.name}-{part}", daemon=True)
            for part, target in (("in", self._write), ("out", self._read), ("err", self._errors))
        ]
        for thread in self._threads:
            thread.start()

    def _note(self, line: str) -> None:
        one_line = " ".join(line.splitlines())  # each note is one line of the plugin's answer
        with self._lock:
            self._count += 1
            self._notes.append((self._count, one_line[:_LINE]))
            while len(self._notes) > _KEEP:
                self._notes.popleft()
                self._dropped_notes += 1
        self._wanted()

    def feed(self, record: dict) -> None:
        with self._lock:
            try:
                self._inbox.put_nowait((self._dropped, record))
            except queue.Full:
                self._dropped += 1
                first = self._dropped == 1
            else:
                self._dropped = first = 0
        if first:
            self._note(
                f"lemonaid: filter {self.filter.name} is not reading its input;"
                " dropping events until it catches up"
            )

    def _write(self) -> None:
        stdin = ty.cast(ty.BinaryIO, self.process.stdin)
        try:
            while (queued := self._inbox.get()) is not None:
                dropped, record = queued
                if dropped:
                    gap = events.gap(f"{dropped} events dropped: the filter read too slowly")
                    stdin.write((json.dumps({**gap, "dropped": dropped}) + "\n").encode())
                stdin.write((json.dumps(record) + "\n").encode())
                stdin.flush()
        except (BrokenPipeError, ValueError, OSError):
            return  # it exited, or stop() closed the pipe; `_read` reports the exit
        finally:
            with contextlib.suppress(OSError):
                stdin.close()

    def _errors(self) -> None:
        for raw in ty.cast(ty.BinaryIO, self.process.stderr):
            line = raw.decode(errors="replace").rstrip("\n")
            self._stderr.append(line)
            _log.info("filter %s: %s", self.filter.name, line)

    def _read(self) -> None:
        for raw in ty.cast(ty.BinaryIO, self.process.stdout):
            if line := raw.decode(errors="replace").rstrip("\n"):
                self._note(line)
        code = self.process.wait()
        self._threads[2].join(timeout=_GRACE)
        if self.stopping:
            return

        said = " / ".join(self._stderr) or "(nothing on stderr)"
        self._note(
            f"lemonaid: filter {self.filter.name} exited with status {code}: {said}."
            " It runs again once its program file changes."
        )

    def exited(self) -> bool:
        return self.process.poll() is not None and not self._threads[1].is_alive()

    def notes(self, after: int) -> tuple[list[tuple[int, str]], int]:
        """The notes after number *after*, forgetting the rest, and how many notes were dropped
        unread since the last call."""
        with self._lock:
            while self._notes and self._notes[0][0] <= after:
                self._notes.popleft()
            dropped, self._dropped_notes = self._dropped_notes, 0
            return list(self._notes), dropped

    def _signal(self, signum: int) -> None:
        with contextlib.suppress(ProcessLookupError, PermissionError):  # macOS: only a zombie left
            os.killpg(self.process.pid, signum)

    def _end(self, grace: float) -> None:
        try:
            self.process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            _log.info("filter %s did not exit when asked; terminating it", self.filter.name)
            self._signal(signal.SIGTERM)
            try:
                self.process.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                self._signal(signal.SIGKILL)
                self.process.wait()
        for thread in self._threads:
            thread.join(timeout=grace)

    def stop(self) -> None:
        """Close the program's input, and end it if it has not exited `_GRACE` later; returns at
        once, so a stubborn program holds up nothing but its own thread."""
        self.stopping = True
        with contextlib.suppress(queue.Full):  # a writer stuck on a full pipe is freed by the kill
            self._inbox.put_nowait(None)
        self._shutdown = threading.Thread(
            target=self._end,
            args=(_GRACE,),
            name=f"slack-filter-{self.filter.name}-stop",
            daemon=True,
        )
        self._shutdown.start()

    def terminate(self) -> None:
        """Send SIGTERM now, for a plugin about to exit; `finish` then ends it. lemonaid gives the
        plugin about a second, and a program in its own session would outlive it."""
        self.stopping = True
        if self.process.poll() is None:
            self._signal(signal.SIGTERM)

    def finish(self, deadline: float) -> None:
        """SIGKILL the program if it is still running at *deadline* (`time.monotonic`)."""
        try:
            self.process.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            self._signal(signal.SIGKILL)
            self.process.wait()

    def stopped(self) -> bool:
        return self.process.poll() is not None
