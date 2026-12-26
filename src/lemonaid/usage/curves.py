"""Each harness's typical week, from its transcripts, when `[usage] weekly_curve` is on."""

import dataclasses
import datetime as dt
import os
from pathlib import Path

from ..harness.codex import daemon_setup
from . import hourly, paths, settings, weekly


def hours(now: float) -> tuple[float, hourly.Hours]:
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    codex = daemon_setup.codex_home()

    return hourly.hours(
        paths.usage_dir() / "hourly.json",
        [
            hourly.claude(claude / "projects"),
            hourly.codex(codex / "sessions", codex / "archived_sessions"),
        ],
        now,
    )


def span(weeks: float, now: float) -> tuple[dt.date, dt.date]:
    """The first day the curve may use, and today, which it never does."""
    today = dt.date.fromtimestamp(now)

    return today - dt.timedelta(days=round(weeks * 7)), today


def curves(config: settings.UsageConfig, now: float) -> dict[str, weekly.Curve]:
    if not config.weekly_curve:
        return {}

    first, today = span(config.curve_weeks, now)
    through, by_harness = hours(now)
    built = {h: weekly.history(v, first, today, None).curve for h, v in by_harness.items()}

    return {h: dataclasses.replace(c, through=through) for h, c in built.items() if c}
