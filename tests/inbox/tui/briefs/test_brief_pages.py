"""The brief view's line of pages: a link to each page of the briefs it shows."""

import asyncio
import types
from pathlib import Path

from textual.widgets._markdown import MarkdownParagraph

from lemonaid.config import Config
from lemonaid.inbox.tui.briefs import brief_pages
from lemonaid.inbox.tui.briefs.brief_popup import BriefPopup
from lemonaid.inbox.tui.briefs.brief_view import BriefView
from lemonaid.pages import store, where

from ..shared import lemons, until


def _section(path):
    return types.SimpleNamespace(path=path)


def test_each_page_of_a_brief_is_a_link_and_none_draws_nothing(tmp_path, monkeypatch):
    source = tmp_path / "page.html"
    source.write_text("<p/>")
    store.add("brief-a", "cost", source)
    store.add("brief-b", "form", source)
    monkeypatch.setattr(where, "stand", lambda: "")

    assert brief_pages.markdown(_section(Path("/b/brief-a.md"))).startswith(
        "**Pages:** [cost](file://"
    )
    assert "brief-b/form/index.html)" in brief_pages.markdown(_section(Path("/b/brief-b.md")))
    assert brief_pages.markdown(_section(None)) == ""
    assert brief_pages.markdown(_section(Path("/b/brief-c.md"))) == ""


def test_an_open_brief_view_shows_a_page_added_or_removed_with_the_brief_unchanged(
    monkeypatch, tmp_path
):
    _, state = lemons(monkeypatch, tmp_path, 1)
    found = state["targets"][0]
    owner = found.attached[0].stem
    source = tmp_path / "page.html"
    source.write_text("<p/>")
    monkeypatch.setattr(where, "stand", lambda: "")

    async def check():
        app = BriefPopup(found, Config())
        async with app.run_test(size=(60, 25)) as pilot:
            await pilot.pause()
            view = app.query_one(BriefView)

            def linked() -> bool:
                return any("Pages:" in p._content.plain for p in view.query(MarkdownParagraph))

            assert not linked()

            store.add(owner, "cost", source)
            view.update_brief(found)
            await until(pilot, linked)

            store.remove(owner, "cost")
            view.update_brief(found)
            await until(pilot, lambda: not linked())

    asyncio.run(check())
