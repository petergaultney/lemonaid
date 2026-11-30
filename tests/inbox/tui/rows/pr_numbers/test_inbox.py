import asyncio
import threading

import pytest

from lemonaid.brief import migrate
from lemonaid.config import PlaceRoot
from lemonaid.front_end.tmux import scratch
from lemonaid.inbox import db
from lemonaid.inbox.tui import app
from lemonaid.inbox.tui.rows import pr_numbers, row_cells

from .shared import table


@pytest.mark.parametrize("position,size", [("top", (160, 12)), ("left", (60, 36))])
def test_hook_number_reaches_both_layouts_without_blocking(monkeypatch, tmp_path, position, size):
    scratch.set_position(position)
    entered = threading.Event()
    release = threading.Event()
    calls = []
    ui_thread = threading.get_ident()

    def lookup(root):
        calls.append(threading.get_ident())
        entered.set()
        assert release.wait(5)
        return {"topic": pr_numbers.PR("123", "https://example.com/pr/123")}

    monkeypatch.setattr(pr_numbers, "refresh", lookup)
    with db.connect() as conn:
        for index in range(2):
            db.add(
                conn,
                f"codex:task{index}",
                "message",
                f"task{index}",
                {"cwd": str(tmp_path), "git_branch": "topic"},
                switch_source="tmux",
                status="read",
            )

    async def check():
        tui = app.LemonaidApp(scratch_mode=True)
        tui.config.places.roots = [PlaceRoot(tmp_path, open_prs="lookup")]
        tui.config.tui.brief_status = False
        async with tui.run_test(size=size) as pilot:
            await pilot.pause()
            assert entered.is_set()
            table = tui.query_one("#main_table", app.ClickToActTable)
            assert table.row_count == 2
            assert all("#123" not in str(table.get_row_at(i)) for i in range(2))
            tui._refresh_inbox()
            assert len(calls) == 1
            assert calls[0] != ui_thread
            release.set()
            for _ in range(20):  # the next periodic refresh draws what the lookup stored
                await pilot.pause(0.1)
                if all("#123" in str(table.get_row_at(i)) for i in range(2)):
                    break
            for i in range(2):
                assert "#123" in " ".join(cell.plain for cell in table.get_row_at(i))
            assert len(calls) == 1
            links = [
                segment.style.link
                for y in range(table.size.height)
                for segment in table.render_line(y)
                if segment.style and segment.style.link
            ]
            assert "https://example.com/pr/123" in links

    try:
        asyncio.run(check())
    finally:
        release.set()


def test_number_precedes_long_name_and_keeps_emoji_prefix():
    notification = db.Notification(
        id=1,
        channel="codex:task",
        message="",
        name="a long task name",
        metadata={},
        status="read",
        created_at=0,
    )
    text = row_cells.name_cell(
        notification,
        {"codex:task": "X"},
        "Name",
        False,
        (pr_numbers.PR("123", "https://example.com/pr/123"),),
    )
    assert text.plain == "X #123 a long task name · Name"


def test_pr_label_emits_a_terminal_hyperlink_without_linking_the_name():
    from rich.console import Console

    n = db.Notification(1, "codex:task", "", "task", {}, "read", 0)
    url = "https://example.com/pr/123"
    text = row_cells.name_cell(n, {}, "", False, (pr_numbers.PR("123", url),))
    console = Console(force_terminal=True, color_system="truecolor")
    with console.capture() as capture:
        console.print(text)
    ansi = capture.get()
    assert url in ansi
    assert "\x1b]8;" in ansi
    assert text.get_style_at_offset(console, 0).link == url
    assert text.get_style_at_offset(console, len("#123 ")).link is None


@pytest.mark.parametrize("position,size", [("top", (160, 12)), ("left", (60, 36))])
@pytest.mark.parametrize("promoted", [False, True])
@pytest.mark.parametrize("count", [2, 20])
def test_multiple_brief_prs_reach_both_layouts(tmp_path, position, size, promoted, count):
    scratch.set_position(position)
    path = tmp_path / "brief.md"
    text = table(*range(6032, 6032 + count))
    path.write_text(migrate.layout(text) if promoted else text)
    with db.connect() as conn:
        db.add(
            conn, "codex:task", "message", "eval commands", {}, switch_source="tmux", status="read"
        )
        pr_numbers.attached.attach(conn, "codex:task", path)

    async def check():
        tui = app.LemonaidApp(scratch_mode=True)
        tui.config.tui.brief_status = False
        async with tui.run_test(size=size) as pilot:
            await pilot.pause()
            widget = tui.query_one("#main_table", app.ClickToActTable)
            row = " ".join(cell.plain for cell in widget.get_row_at(0))
            assert ("#6032 #6033 eval commands" in row) if count == 2 else "#6032" not in row
            links = {
                segment.style.link
                for y in range(widget.size.height)
                for segment in widget.render_line(y)
                if segment.style and segment.style.link
            }
            expected = {
                f"https://github.com/owner/repo/pull/{n}" for n in range(6032, 6032 + count)
            }
            assert expected <= links if count == 2 else not expected & links

    asyncio.run(check())
