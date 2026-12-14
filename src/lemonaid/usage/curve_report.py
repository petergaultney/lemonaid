"""`lemonaid usage curve`: each harness's typical week, the days left out, and a backtest."""

import datetime as dt
import statistics
from collections import abc

from . import backtest, weekly

_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_BLOCK = 3


def _table(curve: weekly.Curve) -> list[str]:
    hours = range(0, 24, _BLOCK)

    return [
        "      " + " ".join(f"{h:02d}-{h + _BLOCK:02d}" for h in hours) + "    day",
        *(
            f"  {name} "
            + " ".join(
                f"{sum(curve.weights[d * 24 + h : d * 24 + h + _BLOCK]) * 100:5.1f}" for h in hours
            )
            + f"  {sum(curve.weights[d * 24 : d * 24 + 24]) * 100:5.0f}%"
            for d, name in enumerate(_DAYS)
        ),
    ]


def _scores(scores: abc.Sequence[backtest.Score]) -> list[str]:
    if not scores:
        return ["  backtest: no whole past window with enough history around it yet"]

    return [
        "  backtest, mean error in points of the window's usage (clock / typical week):",
        *(
            f"    window from {dt.datetime.fromtimestamp(s.start):%a %b %d %H:%M}: "
            f"{s.clock:.1f} / {s.curve:.1f}"
            for s in scores
        ),
        f"    overall: {statistics.mean(s.clock for s in scores):.1f} / "
        f"{statistics.mean(s.curve for s in scores):.1f}",
        "  projected total, mean error in percent of the window's total "
        "(clock / typical week / with the week before):",
        *(
            f"    window from {dt.datetime.fromtimestamp(s.start):%a %b %d %H:%M}: "
            f"{s.projected.clock:.0f} / {s.projected.curve:.0f} / {s.projected.level:.0f}"
            for s in scores
        ),
        f"    overall: {statistics.mean(s.projected.clock for s in scores):.0f} / "
        f"{statistics.mean(s.projected.curve for s in scores):.0f} / "
        f"{statistics.mean(s.projected.level for s in scores):.0f}",
    ]


def _spans(days: abc.Iterable[dt.date]) -> str:
    """Runs of consecutive days, as `Mon Oct 12 - Sun Oct 18, Fri Nov 27`."""
    runs: list[list[dt.date]] = []
    for day in sorted(days):
        if runs and day - runs[-1][-1] == dt.timedelta(days=1):
            runs[-1].append(day)
        else:
            runs.append([day])

    return (
        ", ".join(f"{r[0]:%a %b %d}" + (f" - {r[-1]:%a %b %d}" if len(r) > 1 else "") for r in runs)
        or "none"
    )


def lines(harness: str, history: weekly.History, scores: abc.Sequence[backtest.Score]) -> list[str]:
    head = [
        f"{harness}: {len(history.days)} days of history, left out as light days or weeks: {_spans(history.off)}",
    ]
    if not history.curve:
        return [
            *head,
            "  not enough history for a curve yet (needs 14 kept days, every weekday seen)",
        ]

    return [*head, "  share of a typical week, percent:", *_table(history.curve), *_scores(scores)]
