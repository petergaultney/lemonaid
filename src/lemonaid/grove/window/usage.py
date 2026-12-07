"""The usage table the inbox shows on `U`, as rows the page can draw: each limit window's pace, use,
elapsed time and reset, worst pace first, with the inbox's colors. With `weekly_curve` on, rows carry
the typical week's figures too, and each 7-day window a chart of where it is headed.
"""

import time

from ...config import Config
from ...log import get_logger
from ...usage import color, projection, samples, settings, table

_log = get_logger("grove.window")


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _pace(ratio: float | None, usage: settings.UsageConfig) -> dict:
    return {
        "text": "-" if ratio is None else f"{ratio:.2f}x",
        "color": "" if ratio is None else _hex(color.pace_rgb(ratio, usage.pace_color_ratios)),
    }


def _week(week: table.Week | None, usage: settings.UsageConfig) -> dict | None:
    if week is None:
        return None

    return {
        "pace": _pace(week.pace, usage),
        "elapsed": table.percent_cell(week.elapsed_percent),
        "projected": table.projected_cell(week),
        "projectedColor": ""
        if week.projected_percent is None
        else _hex(color.projection_rgb(week.projected_percent)),
    }


def _row(r: table.Row, usage: settings.UsageConfig) -> dict:
    pace = _pace(r.pace, usage)

    return {
        "window": r.window,
        "pace": pace["text"],
        "paceColor": pace["color"],
        "used": f"{r.used_percent:g}%",
        "usedColor": _hex(color.used_rgb(r.used_percent)),
        "elapsed": table.percent_cell(r.elapsed_percent),
        "resets": r.resets,
        "week": _week(r.week, usage),
    }


def _chart(window: str, p: projection.Projection) -> dict:
    return {
        "window": window,
        "start": p.start,
        "end": p.end,
        "now": p.now,
        "used": p.used_percent,
        "points": [[q.at, q.clock, q.week, q.low, q.high] for q in p.points],
    }


def view(config: Config, now: float | None = None) -> dict:
    """No rows, with a log line, when the usage files can't be read."""
    usage, at = config.usage, now or time.time()
    try:
        current = samples.current_samples(usage)
    except (OSError, ValueError, KeyError, TypeError):
        _log.warning("could not read usage", exc_info=True)
        current = {}

    return {
        "weeklyCurve": usage.weekly_curve,
        "rows": [_row(r, usage) for r in table.rows(current, at, usage)],
        "charts": [
            _chart(key, p)
            for key, s in current.items()
            if (p := projection.projection(s, at, usage))
        ],
    }
