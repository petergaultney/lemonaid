"""A user's questions in a lemon's brief, and the lemon's answers (brief/qa.py)."""

import datetime

import pytest

from lemonaid.brief import check, flags, pr, pr_mentions, qa, render, status, target

_AT = datetime.datetime(2026, 12, 24, 14, 50)
_BRIEF = """\
# Ship it

## Now

- Building.

### Needs Ada

- retry policy: which one?

## Questions

### retry policy

- **Context:** retries pile up.

## Next

- test it

## Watching
"""


def _asked(*questions: str, text: str = _BRIEF) -> str:
    for question in questions:
        text, _ = qa.asked(text, question, _AT)
    return text


def test_a_question_goes_under_the_lemons_own_and_keeps_the_brief_valid():
    text = _asked("Why 30 seconds?", "Which server?")

    assert (
        "- **Context:** retries pile up.\n\n## Q&A\n\n### Q1: Why 30 seconds?\n\n"
        "*Asked 2026-12-24 14:50*\n\n### Q2: Which server?\n\n*Asked 2026-12-24 14:50*\n\n## Next\n"
    ) in text
    assert [(e.number, e.question, e.asked, e.answer) for e in qa.entries(text)] == [
        (1, "Why 30 seconds?", "2026-12-24 14:50", ""),
        (2, "Which server?", "2026-12-24 14:50", ""),
    ]
    assert check.structure(text) == []


@pytest.mark.parametrize("text", ["# Ship it\n", "# Ship it\n\n## Goal\n\nx\n\n## Watching\n"])
def test_a_brief_with_no_now_takes_a_question(text):
    after = _asked("Why?", text=text)

    assert [e.question for e in qa.entries(after)] == ["Why?"]
    assert check.structure(after) == []


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("  two\n lines ", "two lines"),
        ("what about C#", "what about C#"),
        ("is <!-- hidden?", "is &lt;!-- hidden?"),
        ("<wbr>", "&lt;wbr>"),
        ("## why", "## why"),
        ("odd ` tick", "odd ` tick"),
    ],
)
def test_whatever_is_typed_stays_one_question(typed, kept):
    text = _asked(typed, "next")

    assert [e.question for e in qa.entries(text)] == [kept, "next"]
    assert check.structure(text) == []


def _counted(number: int) -> str:
    return flags.with_value(_BRIEF, "Questions asked", str(number))


def test_an_empty_question_is_refused():
    with pytest.raises(ValueError, match="Type a question"):
        qa.asked(_BRIEF, " \n", _AT)


def test_an_answer_keeps_its_markdown_and_its_headings_cant_split_the_brief():
    answer = "## Next\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```\n"
    text = qa.answered(_asked("Why?", "Which?"), 1, answer)

    first, second = qa.entries(text)
    assert first.answer == "**Next**\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```"
    assert first.asked == "2026-12-24 14:50"
    assert [e.number for e in qa.unanswered(text)] == [second.number]
    assert status.split(qa.without(text)).rest == status.split(_BRIEF).rest


def test_a_second_answer_replaces_the_first():
    text = qa.answered(qa.answered(_asked("Why?"), 1, "Because."), 1, "On reflection, no.")

    assert [e.answer for e in qa.entries(text)] == ["On reflection, no."]


def test_an_answer_to_no_question_or_with_nothing_in_it_is_refused():
    text = _asked("Why?")

    with pytest.raises(ValueError, match="no Q7; its questions: Q1"):
        qa.answered(text, 7, "x")
    with pytest.raises(ValueError, match="empty"):
        qa.answered(text, 1, "<!-- later -->\n")


def test_a_lemons_edit_may_not_lose_an_unanswered_question():
    text = _asked("Why?", "Which?")
    half = qa.answered(text, 1, "Because.")

    assert len(qa.dropped(text, _BRIEF)) == 2
    assert [problem.split(",")[0] for problem in qa.dropped(half, _BRIEF)] == [
        "the edit removes Q2"
    ]
    assert qa.dropped(half, half) == []


def test_without_leaves_the_rest_of_the_brief_as_it_was():
    assert qa.without(_asked("Why?")) == _BRIEF
    assert qa.without(_BRIEF) == _BRIEF


def test_a_pr_an_answer_links_is_not_watched():
    url = "https://github.com/ada/repo/pull/7"
    text = qa.answered(_asked("Which PR?"), 1, url)

    assert pr_mentions.nudged(text) == set()


def test_brief_show_prints_each_question_with_its_answer(tmp_path):
    path = tmp_path / "ship.md"
    path.write_text(qa.answered(_asked("Why?", "Which?"), 1, "Because."))

    shown = render.markdown(target.Target([path], [tmp_path], None, [], "Ship it"), 0, pr.no_state)

    assert "**Q1: Why?** (2026-12-24 14:50)\n\nBecause." in shown
    assert "**Q2: Which?** (2026-12-24 14:50)\n\n*No answer yet.*" in shown
    assert shown.count("Because.") == 1


def test_collapsing_is_kept_in_the_brief_until_a_new_answer():
    text = qa.answered(_asked("Why?"), 1, "Because.")
    shut = qa.folded(text, 1, "Why?", True)

    assert "*Asked 2026-12-24 14:50, collapsed*" in shut
    assert [(e.answer, e.asked, e.collapsed) for e in qa.entries(shut)] == [
        ("Because.", "2026-12-24 14:50", True)
    ]
    assert qa.folded(shut, 1, "Why?", False) == text
    assert not qa.entries(qa.answered(shut, 1, "No, wait."))[0].collapsed


def test_deleting_takes_the_question_and_the_section_with_the_last_one():
    text = qa.answered(_asked("Why?", "Which?"), 1, "Because.")
    one = qa.deleted(text, 1, "Why?")

    assert [e.question for e in qa.entries(one)] == ["Which?"]
    assert "Because." not in one
    assert qa.deleted(one, 2, "Which?") == _counted(2)


@pytest.mark.parametrize("opened", ["```python\nx = 1", "~~~\nx", "<!-- later"])
def test_an_answer_that_would_take_in_what_follows_it_is_refused(opened):
    text = _asked("Why?")

    with pytest.raises(ValueError, match="never closes"):
        qa.answered(text, 1, f"See:\n\n{opened}")

    broken = text.replace("14:50*\n", f"14:50*\n\n{opened}\n", 1)  # as a hand edit could leave it
    with pytest.raises(ValueError, match="never closes"):
        qa.deleted(broken, 1, "Why?")


def test_an_answer_that_starts_like_frontmatter_cant_split_the_brief():
    text = qa.answered(_asked("Why?"), 1, "---\n# x\n---")

    assert qa.entries(text)[0].answer == "---\n**x**\n---"


def test_a_deleted_questions_number_is_never_used_again():
    text = qa.deleted(_asked("Why?"), 1, "Why?")
    text = _asked("Which?", text=text)

    assert [e.number for e in qa.entries(text)] == [2]
    with pytest.raises(ValueError, match="no Q1"):
        qa.answered(text, 1, "Late.")


def test_a_view_drawn_before_a_number_was_reused_changes_nothing():
    text = _asked("A new question")

    with pytest.raises(ValueError, match="no Q1: The old one"):
        qa.deleted(text, 1, "The old one")
