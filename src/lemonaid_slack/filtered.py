"""Watches that run a filter program over a channel's events, `lemonaid watch slack <channel>
--filter <program> [--event <kind>]...`: what their `poll` answers, and moving each one's events
from its stream to its program.

Each watch reads its own stream and runs its own copy of the program, started on its first
poll and stopped when lemonaid forgets the watch. Only what the program prints wakes the
lemon. A program that exits is reported once and stays stopped until its program
file changes; a change to it restarts a running one too, once the lemon has
received everything it printed.
"""

import dataclasses
import json
import threading
import time
from collections import abc

from . import events, filter_process, filters, follow, gateway_socket, session, signed_out, streams
from .config import SlackConfig

_EVERY = 60.0

_EXTRA = "uv tool install 'lemonaid-inbox[slack]'"


@dataclasses.dataclass
class _Watch:
    sub: follow.Subscription
    reader: streams.Reader
    runner: filter_process.Runner


def _notice(saved: dict | None, sentence: str, label: str, every: float) -> list[str]:
    """Tell the lemon *sentence* once for this watch, until it next runs, through the watch's
    own cursor: a source-wide `problem` would be cleared by any healthy Slack watch."""
    sentence = " ".join(sentence.splitlines())  # a path may hold any character
    told = saved is not None and saved.get("notice") == sentence
    return [
        *(() if told else ("wake", f"label {label}", "count 1", f"text {sentence}")),
        f"cursor {json.dumps({'notice': sentence})}",
        f"every {every:g}",
    ]


def _wake(
    sub: follow.Subscription, notes: abc.Sequence[tuple[int, str]], dropped: int
) -> list[str]:
    channel, link = sub.conversation.channel, sub.conversation.link
    lines = [
        f"[slack: {channel}, filter {sub.filter}] Slack filter {sub.filter} on channel {link}:",
        *(f"- lemonaid: {dropped} older notes were dropped unread" for _ in range(bool(dropped))),
        *(f"- {line}" for _, line in notes),
    ]
    summary = notes[-1][1] if notes else f"{dropped} notes dropped"
    return [
        "wake",
        f"label {sub.filter}: {summary[:80]}",
        f"count {len(notes) or 1}",
        *(f"text {line}" for line in lines),
    ]


class Filters:
    def __init__(self, ready: abc.Callable[[str], None]) -> None:
        self._ready = ready  # tells lemonaid a watch has notes
        self._lock = threading.Lock()
        self._watches: dict[str, _Watch] = {}
        self._stopping: list[filter_process.Runner] = []  # stopped but maybe not yet exited

    def any(self) -> bool:
        with self._lock:
            return bool(self._watches)

    def _start(self, key: str, sub: follow.Subscription, f: filters.Filter) -> _Watch:
        """Raises OSError when the program cannot start."""
        runner = filter_process.Runner(f, lambda: self._ready(key))
        return _Watch(sub, streams.Reader([sub.conversation.channel]), runner)

    def _current(self, key: str, sub: follow.Subscription, f: filters.Filter, after: int) -> _Watch:
        """The watch's running filter: started, or restarted for a changed program once the lemon
        has had everything the old one printed."""
        with self._lock:
            watch = self._watches.get(key)
        if watch is not None:
            changed = filters.fingerprint(f) != watch.runner.fingerprint
            if not changed or watch.runner.notes(after)[0]:
                return watch

            self._stop(watch.runner)
            runner = filter_process.Runner(f, lambda: self._ready(key))
            started = dataclasses.replace(watch, runner=runner)  # the same stream, uninterrupted
        else:
            started = self._start(key, sub, f)
        with self._lock:
            self._watches[key] = started
        return started

    def answer(
        self,
        key: str,
        sub: follow.Subscription,
        saved: dict | None,
        done: bool,
        settings: SlackConfig,
    ) -> list[str]:
        noun = f"Slack filter {sub.filter} on channel {sub.conversation.link}"
        if done:
            self.forget(key)
            return [f"end Stopped {noun}: your brief is done", "label stopped a Slack filter"]

        current = session.load()
        if signed_out.problem(current):
            if current is None:
                signed_out.mark(None)
            return follow.signed_out_answer(current, settings)

        if not settings.push or not gateway_socket.available():
            why = "off ([slack] push = false)" if not settings.push else f"not installed ({_EXTRA})"
            return _notice(
                saved,
                f"{noun} reads lemonaid's Slack socket, which is {why}",
                "Slack filter needs the socket",
                settings.fetch_every,
            )

        try:
            registered = filters.find(sub.filter, settings.filters_dir)
        except filters.Refused as error:
            self.forget(key)
            return _notice(saved, f"{noun} cannot run: {error}", "Slack filter not found", _EVERY)

        with self._lock:
            known = self._watches.get(key)
        run = known.runner.run if known else ""
        after = saved.get("seq", 0) if saved and run and saved.get("run") == run else 0
        try:
            watch = self._current(key, sub, registered, after)
        except OSError as error:
            self.forget(key)
            return _notice(
                saved,
                f"{noun} could not start {registered.argv[0]} in {registered.cwd}: {error.strerror}",
                "Slack filter could not start",
                _EVERY,
            )

        after = after if watch.runner.run == run else 0
        notes, dropped = watch.runner.notes(after)
        seq = notes[-1][0] if notes else after
        return [
            *(_wake(sub, notes, dropped) if notes or dropped else ()),
            f"cursor {json.dumps({'run': watch.runner.run, 'seq': seq})}",
            f"every {_EVERY:g}",
        ]

    def forget(self, key: str) -> None:
        with self._lock:
            watch = self._watches.pop(key, None)
        if watch is not None:
            self._stop(watch.runner)
            watch.reader.close()

    def pump(self) -> None:
        """Give each running filter the events its stream has received that its watch chose."""
        with self._lock:
            watches = list(self._watches.values())
        for watch in watches:
            for record in watch.reader.drain():
                if events.chosen(record, watch.sub.kinds) and not watch.runner.exited():
                    watch.runner.feed(record)

    def _stop(self, runner: filter_process.Runner) -> None:
        runner.stop()
        with self._lock:
            self._stopping = [r for r in self._stopping if not r.stopped()] + [runner]

    def close(self) -> None:
        """End every filter now, those still stopping included: the plugin is about to exit."""
        with self._lock:
            watches = list(self._watches.items())
        for key, _ in watches:
            self.forget(key)
        with self._lock:
            runners, self._stopping = self._stopping, []
        for runner in runners:
            runner.terminate()
        deadline = time.monotonic() + filter_process.KILL_GRACE  # one wait for them all
        for runner in runners:
            runner.finish(deadline)
