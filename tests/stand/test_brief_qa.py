"""Asking a lemon a question on its page, and the brief's Q&A as the page gets it."""

import json

from lemonaid.brief import pr, qa
from lemonaid.config import Config
from lemonaid.stand import brief_comments, browser_calls, lemon

from .shared import CHANNEL


def _ask(channel: str, question: str) -> str:
    return browser_calls.WebApi.ask(None, channel, question)  # type: ignore[arg-type]


def test_a_question_goes_into_the_lemons_brief_and_its_answer_to_the_page(brief):
    assert "ask" in browser_calls.CALLS
    assert _ask(CHANNEL, "Why?") == ""
    assert _ask(CHANNEL, "Which?") == ""
    brief.write_text(qa.answered(brief.read_text(), 1, "**Because**"))

    [section] = lemon.view(CHANNEL, Config(), pr.no_state)["brief"]["sections"]

    assert [(e["number"], e["question"], e["answer"]) for e in section["asked"]] == [
        (1, "Why?", "**Because**"),
        (2, "Which?", ""),
    ]
    assert section["askable"]


def test_nothing_is_asked_without_a_question_or_a_brief(brief):
    assert "Type a question" in _ask(CHANNEL, " ")
    assert _ask("claude:other", "Why?") == brief_comments.NO_BRIEF


def test_the_page_leaves_out_the_count_of_questions(brief):
    _ask(CHANNEL, "Why?")
    assert "questions-asked: 1" in brief.read_text()

    assert "Questions asked" not in json.dumps(lemon.view(CHANNEL, Config(), pr.no_state)["brief"])


def test_the_page_collapses_and_deletes_an_answer(brief):
    _ask(CHANNEL, "Why?")
    brief.write_text(qa.answered(brief.read_text(), 1, "Because."))
    api = browser_calls.WebApi

    assert {"fold_question", "delete_question"} <= browser_calls.CALLS
    assert api.fold_question(None, CHANNEL, 1, "Why?", True) == ""  # type: ignore[arg-type]
    [section] = lemon.view(CHANNEL, Config(), pr.no_state)["brief"]["sections"]
    assert section["asked"][0]["collapsed"]

    assert "no Q1: Other?" in api.delete_question(None, CHANNEL, 1, "Other?")  # type: ignore[arg-type]
    assert api.delete_question(None, CHANNEL, 1, "Why?") == ""  # type: ignore[arg-type]
    assert qa.entries(brief.read_text()) == ()
