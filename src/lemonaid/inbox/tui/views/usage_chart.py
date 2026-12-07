"""A 7-day window's projection as a text chart: where usage is headed by the clock, by the typical
week, and the range of the past whole weeks, from the window's start to its reset."""

import bisect
import datetime as dt
import math

from rich.text import Text

from ....usage import projection

_GUTTER = 6
_MAX_TOP = 200  # higher projections run off the top, so the 100% line keeps its room
_WEEK = "#f2d94e"
_CLOCK = "#9aa4b2"
_BAND = "#6b5f1e"
_LIMIT = "#ff3228"
_NOW = "#4a5262"


def _top(proj: projection.Projection) -> float:
    last = proj.points[-1]
    highest = max(100.0, last.high, last.week, last.clock)

    return min(_MAX_TOP, math.ceil(highest / 25) * 25)


def _row(value: float, top: float, height: int) -> int | None:
    if value > top:
        return None

    return round((1 - value / top) * (height - 1))


def _day_labels(proj: projection.Projection, width: int) -> str:
    labels = [" "] * width
    day = dt.datetime.fromtimestamp(proj.start).astimezone()
    midnight = day.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1)
    span = proj.end - proj.start
    while midnight.timestamp() < proj.end:
        column = int((midnight.timestamp() - proj.start) / span * width)
        for i, ch in enumerate(midnight.strftime("%a")):
            if column + i < width:
                labels[column + i] = ch
        midnight += dt.timedelta(days=1)

    return "".join(labels)


def _grid(proj: projection.Projection, width: int, height: int) -> list[list[tuple[str, str]]]:
    top = _top(proj)
    times = [p.at for p in proj.points]
    span = proj.end - proj.start
    grid = [[(" ", "")] * width for _ in range(height)]

    def put(row: int | None, column: int, mark: tuple[str, str]) -> None:
        if row is not None:
            grid[row][column] = mark

    now_column = min(width - 1, int((proj.now - proj.start) / span * width))
    for column in range(width):
        t = proj.start + (column + 0.5) / width * span
        p = proj.points[min(len(times) - 1, bisect.bisect_left(times, t))]
        if column == now_column:
            for row in range(height):
                grid[row][column] = ("│", _NOW)
        if t >= proj.now:
            low, high = _row(p.low, top, height), _row(p.high, top, height)
            for row in range(high if high is not None else 0, (low if low is not None else -1) + 1):
                grid[row][column] = ("░", _BAND)
        put(_row(100, top, height), column, ("─", _LIMIT))
        put(_row(p.clock, top, height), column, ("·", _CLOCK))
        put(_row(p.week, top, height), column, ("•", _WEEK))
    put(_row(proj.used_percent, top, height), now_column, ("◆", "bold white"))

    return grid


def _gutter(row: int, top: float, height: int) -> str:
    labels = {0: f"{top:.0f}%", _row(100, top, height): "100%", height - 1: "0%"}

    return f"{labels.get(row, ''):>{_GUTTER - 1}} "


def render(name: str, proj: projection.Projection, width: int, height: int = 8) -> Text:
    plot = max(24, width - _GUTTER)
    top = _top(proj)
    last = proj.points[-1]
    chart = Text(no_wrap=True, overflow="crop")
    chart.append(f"{name}\n", style="bold")
    for row, cells in enumerate(_grid(proj, plot, height)):
        chart.append(_gutter(row, top, height), style="dim")
        for ch, style in cells:
            chart.append(ch, style=style)
        chart.append("\n")
    chart.append(" " * _GUTTER + _day_labels(proj, plot) + "\n", style="dim")
    chart.append(" " * _GUTTER)
    chart.append(f"• typical week {last.week:.0f}% ({last.low:.0f}-{last.high:.0f}%)", style=_WEEK)
    chart.append("   ")
    chart.append(f"· clock {last.clock:.0f}%", style=_CLOCK)
    chart.append("   ")
    chart.append(f"◆ now {proj.used_percent:g}%", style="bold white")
    chart.append("   ")
    chart.append("░ past weeks", style=_BAND)

    return chart
