"""Asking a lemon a question on its page, and the brief's threads as the page gets them."""

import datetime
import json

from lemonaid.brief import pr, responsible
from lemonaid.config import Config
from lemonaid.stand import brief_comments, browser_calls, lemon
from lemonaid.threads import editing, reading

from .shared import CHANNEL


def _ask(channel: str, said: str) -> str:
    return browser_calls.WebApi.start_thread(None, channel, said)  # type: ignore[arg-type]


def _replied(text: str, said: str) -> str:
    return editing.replied(
        text, 1, said, reading.lemon_name(text), datetime.datetime(2026, 12, 24, 15, 5)
    )


def test_a_question_goes_into_the_lemons_brief_and_its_answer_to_the_page(brief):
    assert "start_thread" in browser_calls.CALLS
    assert _ask(CHANNEL, "Why?") == ""
    assert _ask(CHANNEL, "Which?") == ""
    brief.write_text(_replied(brief.read_text(), "**Because**"))

    [section] = lemon.view(CHANNEL, Config(), pr.no_state)["brief"]["sections"]

    assert [(e["number"], e["title"], e["waiting"]) for e in section["asked"]] == [
        (1, "Why?", False),
        (2, "Which?", True),
    ]
    assert [(t["who"], t["yours"], t["text"]) for t in section["asked"][0]["turns"]] == [
        (responsible.default()[0], True, "Why?"),
        (reading.lemon_name(brief.read_text()), False, "**Because**"),
    ]
    assert section["askable"]


def test_nothing_is_asked_without_a_question_or_a_brief(brief):
    assert "Type something" in _ask(CHANNEL, " ")
    assert _ask("claude:other", "Why?") == brief_comments.NO_BRIEF


def test_the_page_leaves_out_the_count_of_threads(brief):
    _ask(CHANNEL, "Why?")
    assert "threads-started: 1" in brief.read_text()

    assert "Threads started" not in json.dumps(lemon.view(CHANNEL, Config(), pr.no_state)["brief"])


def test_the_page_collapses_and_deletes_an_answer(brief):
    _ask(CHANNEL, "Why?")
    brief.write_text(_replied(brief.read_text(), "Because."))
    api = browser_calls.WebApi

    assert {"fold_thread", "delete_thread"} <= browser_calls.CALLS
    assert api.fold_thread(None, CHANNEL, 1, "Why?", True) == ""  # type: ignore[arg-type]
    [section] = lemon.view(CHANNEL, Config(), pr.no_state)["brief"]["sections"]
    assert section["asked"][0]["collapsed"]

    assert "no T1: Other?" in api.delete_thread(None, CHANNEL, 1, "Other?")  # type: ignore[arg-type]
    assert api.delete_thread(None, CHANNEL, 1, "Why?") == ""  # type: ignore[arg-type]
    assert reading.entries(brief.read_text()) == ()


def test_a_reply_from_the_page_opens_the_thread_and_waits_for_the_lemon(brief):
    _ask(CHANNEL, "Why?")
    brief.write_text(editing.folded(_replied(brief.read_text(), "Because."), 1, "Why?", True))
    api = browser_calls.WebApi

    assert "reply_thread" in browser_calls.CALLS
    assert "no T1: Other?" in api.reply_thread(None, CHANNEL, 1, "Other?", "And?")  # type: ignore[arg-type]
    assert api.reply_thread(None, CHANNEL, 1, "Why?", "Since when?") == ""  # type: ignore[arg-type]

    [section] = lemon.view(CHANNEL, Config(), pr.no_state)["brief"]["sections"]
    [entry] = section["asked"]
    assert (entry["waiting"], entry["collapsed"], entry["note"]) == (True, False, "No answer yet")
    assert entry["turns"][-1]["text"] == "Since when?"
