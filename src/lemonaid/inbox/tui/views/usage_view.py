"""The usage pace figure in the header, and the usage view's table."""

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
    ("Resets", 30),
)


def read_samples(config: settings.UsageConfig) -> dict[str, samples.Sample]:
    """Empty, with a log line, when the usage files can't be read."""
    try:
        return samples.current_samples(config)
    except (OSError, ValueError, KeyError, TypeError):
        _log.warning("could not read usage", exc_info=True)

        return {}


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


def setup_table(usage_table: DataTable) -> None:
    for label, width in _COLUMNS:
        usage_table.add_column(label, width=width)


@preserve_scroll
def fill_table(usage_table: DataTable, rows: list[table.Row], config: settings.UsageConfig) -> None:
    usage_table.clear()
    for r in rows:
        used = color.used_rgb(r.used_percent)
        usage_table.add_row(
            r.window,
            Text("-" if r.pace is None else f"{r.pace:.2f}x", style=_rgb(r.pace, config)),
            Text(f"{r.used_percent:g}%", style=f"rgb({used[0]},{used[1]},{used[2]})"),
            table.elapsed_cell(r),
            r.resets,
            key=r.window,
        )


def show(
    header: UsageHeader, current: dict[str, samples.Sample], config: settings.UsageConfig
) -> None:
    header.show_usage(
        overall.overall(current, time.time(), config) if config.overall_pace else None, config
    )
