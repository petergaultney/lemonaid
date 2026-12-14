"""The usage pace figure in the header, and the usage view's table."""

import threading
import time

from rich.text import Text
from textual.content import Content
from textual.widgets import DataTable, Header
from textual.widgets._header import HeaderTitle

from .... import grove_name
from ....log import get_logger
from ....usage import color, overall, samples, settings, table
from ..tables.scroll_position import preserve_scroll
from ..utils import ATTENTION_COLOR

_log = get_logger("inbox.usage_view")

_COLUMNS = (
    ("Window", 28),
    ("Pace", 7),
    ("Used", 7),
    ("Elapsed", 8),
)
_WEEK_COLUMNS = (
    ("Wk pace", 8),
    ("Wk elapsed", 10),
    ("Wk projected", 16),
)
_RESETS = ("Resets", 30)


_read_lock = threading.Lock()
_latest: tuple[float, dict[str, samples.Sample]] | None = None  # (monotonic read end, samples)


def latest_samples() -> dict[str, samples.Sample] | None:
    """What the last read returned, so a view can draw before its own read finishes."""
    return None if _latest is None else _latest[1]


def read_samples(config: settings.UsageConfig) -> dict[str, samples.Sample]:
    """Empty, with a log line, when the usage files can't be read. A read that began while
    another was running shares that one's result instead of asking Codex again."""
    global _latest
    asked = time.monotonic()
    with _read_lock:
        if _latest is not None and _latest[0] >= asked:
            return _latest[1]

        try:
            current = samples.current_samples(config)
        except (OSError, ValueError, KeyError, TypeError):
            _log.warning("could not read usage", exc_info=True)
            current = {}

        _latest = (time.monotonic(), current)

        return current


def _rgb(ratio: float | None, config: settings.UsageConfig) -> str:
    if ratio is None:
        return "dim"

    r, g, b = color.pace_rgb(ratio, config.pace_color_ratios)

    return f"rgb({r},{g},{b})"


def _grove_chip(grove: grove_name.GroveName) -> Content:
    if not (grove.name or grove.color):
        return Content("")

    color = grove.color or ATTENTION_COLOR
    name = grove.name or grove_name.host()
    return Content.assemble((f" {name} ", f"bold {grove_name.ink(color)} on {color}"), "  ")


class UsageHeader(Header):
    """A Header with the grove's name in its color before the title, and the overall pace, colored
    like `lemonaid usage`, after it."""

    _usage: Content = Content("")
    _grove: Content = Content("")

    def format_title(self) -> Content:
        return Content.assemble(self._grove, super().format_title(), self._usage)

    def _redraw(self) -> None:
        for title in self.query(HeaderTitle):  # none while the header composes or is torn down
            title.update(self.format_title())

    def show_grove(self, grove: grove_name.GroveName) -> None:
        self._grove = _grove_chip(grove)
        self._redraw()

    def show_usage(self, figure: overall.Overall | None, config: settings.UsageConfig) -> None:
        self._usage = (
            Content("")
            if figure is None
            else Content.assemble("  ", (f"usage {figure.pace:.2f}x", _rgb(figure.pace, config)))
        )
        self._redraw()


def setup_table(usage_table: DataTable, weekly_curve: bool) -> None:
    """The typical-week columns sit beside the clock's when `weekly_curve` is on."""
    for label, width in (*_COLUMNS, *(_WEEK_COLUMNS if weekly_curve else ()), _RESETS):
        usage_table.add_column(label, width=width)


def _pace(ratio: float | None, config: settings.UsageConfig) -> Text:
    return Text("-" if ratio is None else f"{ratio:.2f}x", style=_rgb(ratio, config))


def _projected(week: table.Week) -> Text:
    if week.projected_percent is None:
        return Text(table.projected_cell(week), style="dim")

    r, g, b = color.projection_rgb(week.projected_percent)
    return Text(table.projected_cell(week), style=f"rgb({r},{g},{b})")


def _week_cells(week: table.Week | None, config: settings.UsageConfig) -> tuple[Text | str, ...]:
    if week is None:
        return ("", "", "")

    return (_pace(week.pace, config), table.percent_cell(week.elapsed_percent), _projected(week))


@preserve_scroll
def fill_table(usage_table: DataTable, rows: list[table.Row], config: settings.UsageConfig) -> None:
    usage_table.clear()
    for r in rows:
        used = color.used_rgb(r.used_percent)
        usage_table.add_row(
            r.window,
            _pace(r.pace, config),
            Text(f"{r.used_percent:g}%", style=f"rgb({used[0]},{used[1]},{used[2]})"),
            table.percent_cell(r.elapsed_percent),
            *(_week_cells(r.week, config) if config.weekly_curve else ()),
            r.resets,
            key=r.window,
        )


def show(
    header: UsageHeader, current: dict[str, samples.Sample], config: settings.UsageConfig
) -> None:
    header.show_usage(
        overall.overall(current, time.time(), config) if config.overall_pace else None, config
    )
