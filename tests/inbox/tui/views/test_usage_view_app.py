"""`U` opens the usage view over the inbox; the header shows the overall pace."""

import asyncio
import dataclasses
import datetime as dt
import threading
import time

from textual.widgets import DataTable, Static
from textual.widgets._header import HeaderTitle

from lemonaid import config as config_mod
from lemonaid import grove_name
from lemonaid.inbox.tui import app as app_mod
from lemonaid.inbox.tui.app import LemonaidApp
from lemonaid.inbox.tui.views import usage_view
from lemonaid.inbox.tui.views.usage_screen import UsageScreen
from lemonaid.usage import samples, weekly

from ....usage.shared import WEEK_S
from ..shared import until


def _half_used(monkeypatch) -> None:
    cfg = config_mod.load_config()
    monkeypatch.setattr(app_mod, "load_config", lambda: cfg)
    now = int(time.time())
    week_minutes = 10080
    half_over = now + week_minutes * 30  # half of the window's seconds
    current = {
        "claude seven_day": samples.Sample(60, half_over, week_minutes),
        "codex primary": samples.Sample(10, half_over, week_minutes),
    }
    monkeypatch.setattr(usage_view, "read_samples", lambda config: current)


def test_header_shows_pace_after_the_subtitle(monkeypatch):
    _half_used(monkeypatch)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            await until(pilot, lambda: "usage" in str(app.query_one(HeaderTitle).render()))
            assert str(app.query_one(HeaderTitle).render()).rstrip().endswith("usage 0.70x")

    asyncio.run(check())


def test_u_opens_the_usage_table_and_back(monkeypatch):
    _half_used(monkeypatch)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            await pilot.press("U")
            await until(pilot, lambda: isinstance(app.screen, UsageScreen))
            table = app.screen.query_one(DataTable)
            await until(pilot, lambda: table.row_count == 2)

            await pilot.press("q")
            await until(pilot, lambda: not isinstance(app.screen, UsageScreen))
            assert app.query_one("#inbox_list").display and app.is_running

    asyncio.run(check())


def test_backspace_closes_the_usage_modal(monkeypatch):
    _half_used(monkeypatch)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            await pilot.press("U")
            await until(pilot, lambda: isinstance(app.screen, UsageScreen))
            await until(pilot, lambda: app.screen.query_one(DataTable).row_count == 2)
            app.screen.query_one(DataTable).focus()

            await pilot.press("backspace")
            await until(pilot, lambda: not isinstance(app.screen, UsageScreen))

    asyncio.run(check())


def test_clicking_outside_the_usage_modal_dismisses_it(monkeypatch):
    _half_used(monkeypatch)
    clicks = []
    monkeypatch.setattr(
        LemonaidApp, "on_click", lambda self, event: clicks.append(event), raising=False
    )

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            await pilot.press("U")
            await until(pilot, lambda: isinstance(app.screen, UsageScreen))
            modal = app.screen
            table = modal.query_one(DataTable)
            await pilot.click(table)
            assert isinstance(app.screen, UsageScreen)

            clicks.clear()
            await pilot.click(offset=(0, 0))
            await until(pilot, lambda: not isinstance(app.screen, UsageScreen))
            assert app.is_running
            assert clicks == []

    asyncio.run(check())


def test_the_grove_name_refresh_reads_the_screen_only_on_the_app_thread(monkeypatch):
    monkeypatch.setattr(grove_name, "current", lambda: grove_name.GroveName("Ada", "#336699"))
    queried_from = []
    for name in ("query", "query_one"):
        real = getattr(LemonaidApp, name)
        monkeypatch.setattr(
            LemonaidApp,
            name,
            lambda self, *args, real=real: (
                queried_from.append(threading.current_thread()) or real(self, *args)
            ),
        )

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            app._refresh_grove_name()
            await until(pilot, lambda: "Ada" in str(app.query_one(HeaderTitle).render()))
            assert set(queried_from) == {threading.main_thread()}  # never the worker's

    asyncio.run(check())


def test_a_header_without_its_title_skips_the_redraw(monkeypatch):
    _half_used(monkeypatch)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            header = app.query_one(usage_view.UsageHeader)
            await header.query_one(HeaderTitle).remove()
            header.show_grove(grove_name.GroveName("Ada", "#336699"))
            app._show_usage(usage_view.read_samples(app.config.usage))
            await pilot.pause()
            assert app.is_running

    asyncio.run(check())


def test_a_typical_week_adds_its_columns_and_a_chart(monkeypatch):
    cfg = config_mod.load_config()
    cfg = dataclasses.replace(cfg, usage=dataclasses.replace(cfg.usage, weekly_curve=True))
    monkeypatch.setattr(app_mod, "load_config", lambda: cfg)
    even = tuple([1 / 168] * 168)  # any hour of the week, so the chart doesn't depend on today
    current = {
        "claude seven_day": samples.Sample(
            30, int(time.time() + WEEK_S * 3 / 4), 10080, weekly.Curve(even, (even,), dt.UTC)
        )
    }
    monkeypatch.setattr(usage_view, "read_samples", lambda config: current)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(140, 50)) as pilot:
            await pilot.press("U")
            await until(pilot, lambda: isinstance(app.screen, UsageScreen))
            table = app.screen.query_one(DataTable)
            await until(pilot, lambda: table.row_count == 1)
            charts = str(app.screen.query_one("#usage_charts", Static).render())

            assert [str(c.label) for c in table.columns.values()][4:7] == [
                "Wk pace",
                "Wk elapsed",
                "Wk projected",
            ]
            assert "claude seven_day" in charts and "typical week" in charts

    asyncio.run(check())
