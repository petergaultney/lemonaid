"""Asking a lemon a question in a brief view, and reading its answers there."""

import asyncio

from textual.widgets import Input, Markdown

from lemonaid.brief import threads
from lemonaid.inbox.tui.briefs import brief_threads
from lemonaid.inbox.tui.briefs.brief_questions import AnswerScreen
from lemonaid.inbox.tui.briefs.brief_view import BriefView

from .test_brief_question_keys import _attached_brief, _messages, _popup

_LONG = "\n".join(f"- step {i}" for i in range(60))
_BRIEF = f"# Ship it\n\n## Now\n\n- Building.\n\n## Goal\n\n{_LONG}\n"


def test_a_typed_question_goes_into_the_brief_and_to_the_lemon():
    path, inbox = _attached_brief(_BRIEF)

    async def run() -> None:
        app = _popup(path)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            await pilot.press("t")
            assert isinstance(app.screen, AnswerScreen)
            app.screen.query_one(Input).value = "Why [30] seconds?"
            await pilot.press("enter")
            await pilot.pause()
            app.query_one(BriefView).update_brief(app._found)
            await pilot.pause()
            [entry] = app.query(brief_threads.Entry)
            assert "T1: Why [30] seconds?" in str(entry.title)

    asyncio.run(run())

    assert [e.question for e in threads.unanswered(path.read_text())] == ["Why [30] seconds?"]
    [message] = _messages(inbox)
    assert message.startswith("T1, a thread from your brief view: Why [30] seconds?")
    assert "lemonaid brief reply --self 1 -" in message


def test_escape_asks_nothing():
    path, inbox = _attached_brief(_BRIEF)

    async def run() -> None:
        app = _popup(path)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            await pilot.press("t", "x", "escape")
            await pilot.pause()
            assert app.is_running

    asyncio.run(run())

    assert threads.entries(path.read_text()) == ()
    assert _messages(inbox) == []


def test_the_key_goes_through_the_answers_drawn_as_markdown():
    text = _BRIEF.replace(
        "## Goal",
        "## Threads\n\n### T1: Why?\n\n#### Ada (2026-12-24 14:50)\n\nWhy?\n\n"
        f"#### MotorHoe (2026-12-24 15:05)\n\n{_LONG}\n\n"
        "### T2: Which?\n\n#### Ada (2026-12-24 14:51)\n\nWhich?\n\n"
        "#### MotorHoe (2026-12-24 15:06)\n\n**The second** one.\n\n## Goal",
    )
    path, _ = _attached_brief(text)

    async def run() -> None:
        app = _popup(path)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            view = app.query_one(BriefView)
            first, second = app.query(brief_threads.Entry)
            assert [m.source for m in second.query(Markdown)] == ["Which?", "**The second** one."]
            assert [str(w.render()) for w in second.query(".who")] == [
                "You \u00b7 2026-12-24 14:51",
                "MotorHoe \u00b7 2026-12-24 15:06",
            ]

            for entry in (first, second, first):
                await pilot.press("v")
                await pilot.pause()
                assert entry.has_class("current")
                assert entry.region.y == view.region.y

    asyncio.run(run())


def test_an_answer_is_collapsed_in_the_brief_and_deleted_once_confirmed():
    text = _BRIEF.replace(
        "## Goal",
        "## Threads\n\n### T1: Why?\n\n#### Ada (2026-12-24 14:50)\n\nWhy?\n\n#### MotorHoe (2026-12-24 15:05)\n\nBecause.\n\n"
        "### T2: Which?\n\n#### Ada (2026-12-24 14:51)\n\nWhich?\n\n## Goal",
    )
    path, inbox = _attached_brief(text)

    async def run() -> None:
        app = _popup(path)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            await pilot.press("z", "X")  # nothing is chosen yet
            assert path.read_text().count("collapsed") == 0
            assert not isinstance(app.screen, brief_threads.DeleteScreen)

            await pilot.press("v", "z")
            await pilot.pause()
            assert [e.collapsed for e in threads.entries(path.read_text())] == [True, False]
            app.query_one(BriefView).update_brief(app._found)
            await pilot.pause()
            assert [e.collapsed for e in app.query(brief_threads.Entry)] == [True, False]

            await pilot.press("X", "escape")
            await pilot.pause()
            assert len(threads.entries(path.read_text())) == 2

            await pilot.press("X", "enter")
            await pilot.pause()
            assert [e.number for e in threads.entries(path.read_text())] == [2]
            app.query_one(BriefView).update_brief(app._found)
            await pilot.pause()
            await pilot.press("v", "X", "enter")
            await pilot.pause()

    asyncio.run(run())

    assert "Threads" not in path.read_text()
    assert _messages(inbox) == ["T2 is withdrawn, so don't answer it: Which?"]


def test_a_thread_still_waiting_for_an_answer_is_kept_collapsed_too():
    waiting = "## Threads\n\n### T1: Why?\n\n#### Ada (2026-12-24 14:50)\n\nWhy?\n\n## Goal"
    path, _ = _attached_brief(_BRIEF.replace("## Goal", waiting))

    async def run() -> None:
        app = _popup(path)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            await pilot.press("v", "z")
            await pilot.pause()

    asyncio.run(run())

    [entry] = threads.entries(path.read_text())
    assert entry.collapsed
    assert entry.waiting
