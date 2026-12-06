"""The inbox starts the grove popup's resident ahead of use, in a worker."""

import asyncio
import subprocess

from lemonaid.front_end.tmux import fast_popup
from lemonaid.inbox.tui.app import LemonaidApp

from .shared import until


def test_a_tmux_too_slow_to_start_the_popup_leaves_the_inbox_running(monkeypatch):
    asked = []

    def slow(*args: str) -> subprocess.CompletedProcess[str]:
        asked.append(args)
        raise subprocess.TimeoutExpired(["tmux", *args], 2.0)

    monkeypatch.setattr(fast_popup, "_tmux", slow)

    async def check() -> None:
        app = LemonaidApp()
        async with app.run_test(size=(120, 30)) as pilot:
            await until(pilot, lambda: asked)
            await pilot.pause(0.2)
            assert app.is_running

    asyncio.run(check())
