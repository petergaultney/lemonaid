"""`lemonaid usage`: Claude and Codex subscription usage, and alerts as it crosses thresholds.

Without `--watch`, prints one line per limit window and exits. With `--watch`, blocks until a
window crosses a step (every 20% by default) or its pace projects running out before the
reset, prints one line per alert, and exits, so a Claude background Bash task wakes its session
once. Thresholds are set in the `[usage]` config table. A watch with a lemon identity registers
as a `usage` waiter, so a lemon stops it with `lemonaid watch stop --self usage`. The summary
colors usage by pace and the
projection at reset by closeness to the cap (red means reaching it) when stdout is a terminal
and `NO_COLOR` is unset. Claude data comes from the statusLine command,
`lemonaid-claude-statusline`, so it updates only while a Claude session is running.
"""

import argparse
import dataclasses
import datetime as dt
import os
import sys
import time

from .. import config
from ..watch import registry
from . import alerts, backtest, curve_report, curves, samples, settings, state, summary, weekly


def _watch(thresholds: settings.UsageConfig) -> int:
    """Wait for an alert. With a lemon identity, register as its `usage` waiter, so `watch stop --self usage` ends it."""
    channel = registry.owner_channel()
    if not channel:
        print(
            "usage --watch has no lemon identity, so `lemonaid watch stop` cannot stop it. "
            "Stop it by its task or pid.",
            file=sys.stderr,
        )
        return _wait_for_alert(thresholds)

    with registry.registered("usage", (), channel, "lemonaid usage --watch"):
        return _wait_for_alert(thresholds)


def _wait_for_alert(thresholds: settings.UsageConfig) -> int:
    while True:
        new_state, lines = alerts.crossings(
            state.load(), samples.current_samples(thresholds), time.time(), thresholds
        )
        state.save(new_state)
        if lines:
            print("\n".join(lines), flush=True)

            return 0

        time.sleep(thresholds.poll_seconds)


def _use_color(a: argparse.Namespace) -> bool:
    return not a.no_color and sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _next_monday(now: float) -> float:
    today = dt.date.fromtimestamp(now)

    return dt.datetime.combine(
        today + dt.timedelta(days=7 - today.weekday()), dt.time()
    ).timestamp()


def _curve(thresholds: settings.UsageConfig) -> int:
    now = time.time()
    resets = {
        key.split()[0]: s.resets_at
        for key, s in samples.current_samples(
            dataclasses.replace(thresholds, weekly_curve=False)
        ).items()
        if s.window_minutes == samples.WEEK_MINUTES
    }
    first, today = curves.span(thresholds.curve_weeks, now)
    start_of_today = dt.datetime.combine(today, dt.time()).timestamp()
    for harness, hours in sorted(curves.hours(now)[1].items()):
        history = weekly.history(hours, first, today, None)
        starts = backtest.past_starts(
            resets.get(harness, _next_monday(now)),
            max(min(hours, default=now), dt.datetime.combine(first, dt.time()).timestamp()),
            start_of_today,
        )
        scores = [
            s
            for start in starts
            if (s := backtest.score(hours, start, first, today, None, history.off))
        ]
        print("\n".join(curve_report.lines(harness, history, scores)))

    return 0


def run(a: argparse.Namespace) -> int:
    thresholds = config.load_config().usage
    if a.curve:
        return _curve(thresholds)

    if a.watch:
        return _watch(thresholds)

    current = samples.current_samples(thresholds)
    if not current:
        print(
            "no usage data yet (needs a Claude session with lemonaid-claude-statusline, or a Codex that can be asked)"
        )

        return 1

    print("\n".join(summary.lines(current, time.time(), thresholds, _use_color(a))))

    return 0


def setup_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "usage",
        help="Claude and Codex subscription usage; --watch blocks until an alert",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--no-color", action="store_true", help="never color the summary")
    parser.add_argument(
        "--watch", action="store_true", help="block until the next alert, print it, and exit"
    )
    parser.add_argument(
        "--curve",
        action="store_true",
        help="print each harness's typical week from its transcripts, and how well it would have "
        "predicted past 7-day windows",
    )
    parser.set_defaults(func=run)
