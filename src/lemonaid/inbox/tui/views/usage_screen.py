"""The usage view: each limit window's pace, projection and reset, as a modal over the inbox or a brief,
with a chart of each window judged against a typical week."""

import time

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import DataTable, Label, Static

from ....config import Config
from ....usage import projection, samples, table
from ..tables.scroll_position import StableTable
from . import usage_chart, usage_view


class UsageScreen(ModalScreen[None]):
    CSS = """
    UsageScreen {
        align: center middle;
    }

    UsageScreen > VerticalScroll {
        width: 100%;
        height: auto;
        max-height: 100%;
        padding: 0 1;
        background: $surface;
        border: thick $primary;
    }

    UsageScreen .title {
        width: 100%;
        text-align: center;
        text-style: bold;
    }

    UsageScreen DataTable {
        height: auto;
        max-height: 85vh;  /* scrolls itself, leaving room for the title and border */
    }

    UsageScreen #usage_charts {
        height: auto;
        padding: 1 0 0 0;
        text-wrap: nowrap;  /* wrapping strips each line's leading spaces, which place the chart */
        text-overflow: clip;
    }
    """

    def __init__(self, config: Config) -> None:
        super().__init__()
        self._config = config
        self._read_back = False  # once True, older figures no longer replace the table
        for key in {self._config.tui.keybindings.usage_view, "escape", "q", "backspace"}:
            self._bindings.bind(key, "dismiss", "Close", show=False)

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Label("Usage", classes="title")
            yield StableTable(id="usage_modal_table", cursor_type="none")
            yield Static(id="usage_charts")

    def on_click(self, event: events.Click) -> None:
        if event.widget and self.query_one(VerticalScroll) in event.widget.ancestors_with_self:
            return

        event.stop()
        self.dismiss()

    def on_mount(self) -> None:
        usage_view.setup_table(self.query_one(DataTable), self._config.usage.weekly_curve)
        if (latest := usage_view.latest_samples()) is not None:
            self.call_after_refresh(self._fill_stale, latest)
        self._load()
        self.set_interval(self._config.usage.poll_seconds, self._load)

    def _load(self) -> None:
        def read() -> None:
            current = usage_view.read_samples(self._config.usage)
            self.app.call_from_thread(self._fill_read, current)

        self.run_worker(read, thread=True, group="usage-modal", exclusive=True)

    def _charts(self, current: dict[str, samples.Sample], now: float) -> Text:
        width = (self.query_one("#usage_charts").content_size.width or self.app.size.width) - 4
        charts = [
            usage_chart.render(key, p, width)
            for key, s in current.items()
            if (p := projection.projection(s, now, self._config.usage))
        ]

        return Text("\n\n", no_wrap=True, overflow="crop").join(charts)

    def _fill_read(self, current: dict[str, samples.Sample]) -> None:
        self._read_back = True
        self._fill(current)

    def _fill_stale(self, current: dict[str, samples.Sample]) -> None:
        if not self._read_back:
            self._fill(current)

    def _fill(self, current: dict[str, samples.Sample]) -> None:
        if self.is_mounted:
            now = time.time()
            usage_view.fill_table(
                self.query_one(DataTable),
                table.rows(current, now, self._config.usage),
                self._config.usage,
            )
            self.query_one("#usage_charts", Static).update(self._charts(current, now))
