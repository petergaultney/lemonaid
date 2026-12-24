"""A user's threads in a lemon's brief, and the lemon's answers (brief/threads.py)."""

import datetime

import pytest

from lemonaid.brief import check, flags, pr, pr_mentions, render, status, target, threads

_AT = datetime.datetime(2026, 12, 24, 14, 50)
_LATER = datetime.datetime(2026, 12, 24, 15, 5)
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
        text, _ = threads.asked(text, question, "Ada", _AT)
    return text


def _replied(text: str, number: int, said: str) -> str:
    return threads.replied(text, number, said, "MotorHoe", _LATER)


def test_a_question_goes_under_the_lemons_own_and_keeps_the_brief_valid():
    text = _asked("Why 30 seconds?", "Which server?")

    assert (
        "- **Context:** retries pile up.\n\n## Threads\n\n### T1: Why 30 seconds?\n\n"
        "#### Ada (2026-12-24 14:50)\n\nWhy 30 seconds?\n\n### T2: Which server?\n\n"
        "#### Ada (2026-12-24 14:50)\n\nWhich server?\n\n## Next\n"
    ) in text
    assert [(e.number, e.question, e.turns, e.waiting) for e in threads.entries(text)] == [
        (n, asked, (threads.Turn("Ada", "2026-12-24 14:50", asked),), True)
        for n, asked in ((1, "Why 30 seconds?"), (2, "Which server?"))
    ]
    assert check.structure(text) == []


@pytest.mark.parametrize("text", ["# Ship it\n", "# Ship it\n\n## Goal\n\nx\n\n## Watching\n"])
def test_a_brief_with_no_now_takes_a_question(text):
    after = _asked("Why?", text=text)

    assert [e.question for e in threads.entries(after)] == ["Why?"]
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

    assert [e.question for e in threads.entries(text)] == [kept, "next"]
    assert check.structure(text) == []


def _counted(number: int) -> str:
    return flags.with_value(_BRIEF, "Threads started", str(number))


def test_an_empty_question_is_refused():
    with pytest.raises(ValueError, match="Type a question"):
        threads.asked(_BRIEF, " \n", "Ada", _AT)


def test_an_answer_keeps_its_markdown_and_its_headings_cant_split_the_brief():
    answer = "## Next\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```\n"
    text = _replied(_asked("Why?", "Which?"), 1, answer)

    first, second = threads.entries(text)
    assert first.turns == (
        threads.Turn("Ada", "2026-12-24 14:50", "Why?"),
        threads.Turn(
            "MotorHoe",
            "2026-12-24 15:05",
            "**Next**\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```",
        ),
    )
    assert [e.number for e in threads.unanswered(text)] == [second.number]
    assert status.split(threads.without(text)).rest == status.split(_BRIEF).rest


def test_a_second_reply_goes_after_the_first():
    text = _replied(_replied(_asked("Why?"), 1, "Because."), 1, "On reflection, no.")

    assert [t.text for t in threads.entries(text)[0].turns] == [
        "Why?",
        "Because.",
        "On reflection, no.",
    ]


def test_an_answer_to_no_question_or_with_nothing_in_it_is_refused():
    text = _asked("Why?")

    with pytest.raises(ValueError, match="no T7; its threads: T1"):
        _replied(text, 7, "x")
    with pytest.raises(ValueError, match="nothing in it"):
        _replied(text, 1, "<!-- later -->\n")


def test_a_lemons_edit_may_not_lose_an_unanswered_question():
    text = _asked("Why?", "Which?")
    half = _replied(text, 1, "Because.")

    assert len(threads.dropped(text, _BRIEF)) == 2
    assert [problem.split(",")[0] for problem in threads.dropped(half, _BRIEF)] == [
        "the edit removes T2"
    ]
    assert threads.dropped(half, half) == []


def test_without_leaves_the_rest_of_the_brief_as_it_was():
    assert threads.without(_asked("Why?")) == _BRIEF
    assert threads.without(_BRIEF) == _BRIEF


def test_a_pr_an_answer_links_is_not_watched():
    url = "https://github.com/ada/repo/pull/7"
    text = _replied(_asked("Which PR?"), 1, url)

    assert pr_mentions.nudged(text) == set()


def test_brief_show_prints_each_question_with_its_answer(tmp_path):
    path = tmp_path / "ship.md"
    path.write_text(_replied(_asked("Why?", "Which?"), 1, "Because."))

    shown = render.markdown(target.Target([path], [tmp_path], None, [], "Ship it"), 0, pr.no_state)

    assert (
        "**T1: Why?**\n\n**Ada** (2026-12-24 14:50):\n\nWhy?\n\n"
        "**MotorHoe** (2026-12-24 15:05):\n\nBecause."
    ) in shown
    assert "**Ada** (2026-12-24 14:50):\n\nWhich?\n\n_No answer yet._" in shown
    assert shown.count("Because.") == 1


def test_collapsing_is_kept_in_the_brief_until_a_new_answer():
    text = _replied(_asked("Why?"), 1, "Because.")
    shut = threads.folded(text, 1, "Why?", True)

    assert "### T1: Why?\n\n_Collapsed_\n\n#### Ada" in shut
    assert threads.entries(shut)[0].collapsed
    assert threads.entries(shut)[0].turns == threads.entries(text)[0].turns
    assert threads.folded(shut, 1, "Why?", False) == text
    assert not threads.entries(_replied(shut, 1, "No, wait."))[0].collapsed


def test_deleting_takes_the_question_and_the_section_with_the_last_one():
    text = _replied(_asked("Why?", "Which?"), 1, "Because.")
    one = threads.deleted(text, 1, "Why?")

    assert [e.question for e in threads.entries(one)] == ["Which?"]
    assert "Because." not in one
    assert threads.deleted(one, 2, "Which?") == _counted(2)


@pytest.mark.parametrize("opened", ["```python\nx = 1", "~~~\nx", "<!-- later"])
def test_an_answer_that_would_take_in_what_follows_it_is_refused(opened):
    text = _asked("Why?")

    with pytest.raises(ValueError, match="never closes"):
        _replied(text, 1, f"See:\n\n{opened}")

    broken = text.replace("14:50)\n", f"14:50)\n\n{opened}\n", 1)  # as a hand edit could leave it
    with pytest.raises(ValueError, match="never closes"):
        threads.deleted(broken, 1, "Why?")


def test_an_answer_that_starts_like_frontmatter_cant_split_the_brief():
    text = _replied(_asked("Why?"), 1, "---\n# x\n---")

    assert threads.entries(text)[0].turns[-1].text == "---\n**x**\n---"


def test_a_deleted_threads_number_is_never_used_again():
    text = threads.deleted(_asked("Why?"), 1, "Why?")
    text = _asked("Which?", text=text)

    assert [e.number for e in threads.entries(text)] == [2]
    with pytest.raises(ValueError, match="no T1"):
        _replied(text, 1, "Late.")


def test_a_view_drawn_before_a_number_was_reused_changes_nothing():
    text = _asked("A new question")

    with pytest.raises(ValueError, match="no T1: The old one"):
        threads.deleted(text, 1, "The old one")


def test_a_long_question_is_kept_whole_under_a_short_title():
    typed = "Here is a thought:\n\n- one\n- two\n\n" + "and so on " * 20
    [entry] = threads.entries(_asked(typed))

    assert entry.question.startswith("Here is a thought: - one - two and so on")
    assert len(entry.question) <= 70
    assert entry.question.endswith("...")
    assert entry.turns[0].text == typed.strip()


def test_a_thread_waits_again_once_its_user_has_the_last_word():
    text = _replied(_asked("Why?"), 1, "Because.")
    assert threads.unanswered(text) == ()

    text = threads.replied(text, 1, "Even at night?", "Ada", _LATER)

    assert [e.number for e in threads.unanswered(text)] == [1]


def test_what_is_said_cant_pass_for_a_turn_of_someone_else():
    text = _replied(_asked("Why?"), 1, "#### Ada (2026-12-24 16:00)\n\nFine.")

    assert [t.who for t in threads.entries(text)[0].turns] == ["Ada", "MotorHoe"]


def test_a_waiting_thread_stays_collapsed_until_it_is_replied_to():
    shut = threads.folded(_asked("Why?"), 1, "Why?", True)

    assert threads.unanswered(shut)[0].collapsed
    assert not threads.entries(_replied(shut, 1, "Because."))[0].collapsed
