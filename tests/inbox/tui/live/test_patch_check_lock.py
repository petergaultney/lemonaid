"""The Claude patch check can finish while another process holds the database locked."""

import asyncio
import sqlite3

from lemonaid.inbox import db
from lemonaid.inbox.tui.app import LemonaidApp
from lemonaid.inbox.tui.status_notice import StatusLine


def _add(name: str) -> None:
    with db.connect() as conn:
        db.add(conn, f"claude:{name}", "message", name, {"cwd": "/tmp"})


def test_a_patch_check_finishing_under_a_database_lock_leaves_the_app_running():
    _add("worker")

    async def run() -> tuple[bool, str | None]:
        app = LemonaidApp()
        async with app.run_test(size=(120, 20)) as pilot:
            await pilot.pause()
            locker = sqlite3.connect(db.get_db_path())
            locker.execute("BEGIN EXCLUSIVE")
            try:
                app._set_patch_status("unpatched")
                await pilot.pause(0.3)
            finally:
                locker.rollback()
            return app.is_running, app._claude_patch_status

    running, status = asyncio.run(run())

    assert running
    assert status == "unpatched"


def test_a_patch_check_finishing_in_history_keeps_its_status_line():
    async def run() -> tuple[str, str]:
        app = LemonaidApp()
        async with app.run_test(size=(120, 20)) as pilot:
            await pilot.pause()
            app._set_history_mode(True)
            before = str(app.query_one(StatusLine).render())
            app._set_patch_status("unpatched")
            return before, str(app.query_one(StatusLine).render())

    before, after = asyncio.run(run())

    assert after == before
