"""A row without a resume command offers a persistent explanation and archive action."""

import asyncio

from textual.containers import Vertical
from textual.widgets import Label

from lemonaid import config as config_mod
from lemonaid.inbox import db, session_watcher
from lemonaid.inbox.tui.app import LemonaidApp
from lemonaid.inbox.tui.switching.resume_error import ResumeErrorScreen

from ..shared import detach


def _dead_row() -> db.Notification:
    with db.connect() as conn:
        return db.add(
            conn,
            "unknown:01a0ee30-a636-7e50-9119-c4e7e5cc8af9",
            "waiting",
            "reviewer",
            {"cwd": "/gone/review", "session_id": "01a0ee30"},
            switch_source="tmux",
        )


def _select_then_press(monkeypatch, key: str) -> tuple[type, str]:
    notification = _dead_row()
    monkeypatch.setattr(session_watcher, "archive_channel", lambda channel, why: None)
    monkeypatch.setattr(
        "lemonaid.inbox.tui.switching.inbox_switch.handle_notification", lambda *a, **k: False
    )

    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(120, 20)) as pilot:
            await pilot.pause()
            app._switch_to_notification(notification)
            await pilot.pause()
            shown = type(app.screen)
            await pilot.press(key)
            await pilot.pause()
            return shown

    shown = asyncio.run(run())
    with db.connect() as conn:
        return shown, db.get(conn, notification.id).status


def test_capital_a_archives_the_row(monkeypatch):
    assert _select_then_press(monkeypatch, "A") == (ResumeErrorScreen, "archived")


def test_escape_closes_without_archiving(monkeypatch):
    assert _select_then_press(monkeypatch, "escape") == (ResumeErrorScreen, "unread")


def test_arrow_keys_do_not_dismiss_resume_failure(monkeypatch):
    row = _dead_row()
    monkeypatch.setattr(
        "lemonaid.inbox.tui.switching.inbox_switch.handle_notification", lambda *a, **k: False
    )

    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(50, 30)) as pilot:
            app._switch_to_notification(row)
            await pilot.pause()
            screen = app.screen
            await pilot.press("down", "up", "x")
            assert app.screen is screen
            await pilot.press("escape")
            assert app.screen is not screen

    asyncio.run(run())


def test_missing_directory_without_tmux_destination_shows_fallback_command(monkeypatch, tmp_path):
    with db.connect() as conn:
        row = db.add(
            conn,
            "codex:id",
            "waiting",
            "detached",
            {"cwd": str(tmp_path / "gone"), "session_id": "id"},
            switch_source="tmux",
        )
    monkeypatch.setattr(session_watcher, "start", lambda *a, **k: None)  # it would archive the row
    monkeypatch.setattr(
        "lemonaid.inbox.tui.switching.inbox_switch.handle_notification", lambda *a, **k: False
    )

    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(50, 30)) as pilot:
            detach(app, {row.channel})
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, ResumeErrorScreen)
            assert str(tmp_path / "gone") in app.screen._details
            assert "codex resume id --cd" in app.screen._details
            assert str(tmp_path) in app.screen._details
            await pilot.press("down", "up")
            assert isinstance(app.screen, ResumeErrorScreen)
            await pilot.press("escape")

    asyncio.run(run())
    assert not (tmp_path / "gone").exists()


def test_resume_error_wraps_and_scrolls_long_instructions():
    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(40, 15)) as pilot:
            details = "cd /a/long/directory && codex resume session-id --cd /a/long/directory\n" * 8
            app.push_screen(
                ResumeErrorScreen(
                    "Cannot resume here",
                    "Choose a session and run the displayed command.",
                    details=details,
                )
            )
            await pilot.pause()
            screen = app.screen
            assert screen.query_one(".details", Label).size.height > 1
            container = screen.query_one(Vertical)
            assert container.max_scroll_y > 0
            await pilot.press("pagedown")
            assert app.screen is screen
            assert container.scroll_y > 0
            await pilot.press("escape")

    asyncio.run(run())


def test_the_accept_key_is_configurable(monkeypatch):
    cfg = config_mod.Config()
    cfg.tui.keybindings.dialog_accept = "a"
    monkeypatch.setattr("lemonaid.inbox.tui.app.load_config", lambda: cfg)

    assert _select_then_press(monkeypatch, "a") == (ResumeErrorScreen, "archived")
    assert _select_then_press(monkeypatch, "A") == (ResumeErrorScreen, "unread")


def test_a_document_that_cannot_be_opened_is_not_called_a_gone_pane(monkeypatch):
    uri = "file:///notes/a[1].md"
    monkeypatch.setattr("lemonaid.system_open.succeeded", lambda *_: False)
    with db.connect() as conn:
        row = db.add(conn, "my-tool:a", "2 replies", "a.md", {"open_uri": uri})

    async def run():
        app = LemonaidApp()
        async with app.run_test(size=(120, 20)) as pilot:
            await pilot.pause()
            before = app.screen
            app._switch_to_notification(row)
            await pilot.pause()
            return app.screen is before, [toast.message for toast in app._notifications]

    assert asyncio.run(run()) == (True, [f"Could not open {uri}"])
