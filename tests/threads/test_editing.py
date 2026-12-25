"""A user's threads in a lemon's brief, and the lemon's answers (brief/threads.py)."""

import datetime

import pytest

from lemonaid.brief import check, flags, pr, pr_mentions, render, status, target
from lemonaid.threads import editing, reading, record

_AT = datetime.datetime(2026, 12, 24, 14, 50)
_LATER = datetime.datetime(2026, 12, 24, 15, 5)
_BRIEF = """\
# Ship it

Brief-ID: MotorHoe.ship-it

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
        text, _ = editing.started(text, editing.shown(question), "Ada", _AT)
    return text


def _replied(text: str, number: int, said: str) -> str:
    return editing.replied(text, number, said, "MotorHoe", _LATER)


def test_a_question_goes_under_the_lemons_own_and_keeps_the_brief_valid():
    text = _asked("Why 30 seconds?", "Which server?")

    assert (
        "- **Context:** retries pile up.\n\n## Threads\n\n### T1: Why 30 seconds?\n\n"
        "#### Ada (2026-12-24 14:50)\n\nWhy 30 seconds?\n\n### T2: Which server?\n\n"
        "#### Ada (2026-12-24 14:50)\n\nWhich server?\n\n## Next\n"
    ) in text
    assert [(e.number, e.title, e.turns, e.waiting) for e in reading.entries(text)] == [
        (n, asked, (record.Turn("Ada", "2026-12-24 14:50", asked, False),), True)
        for n, asked in ((1, "Why 30 seconds?"), (2, "Which server?"))
    ]
    assert check.structure(text) == []


@pytest.mark.parametrize("text", ["# Ship it\n", "# Ship it\n\n## Goal\n\nx\n\n## Watching\n"])
def test_a_brief_with_no_now_takes_a_question(text):
    after = _asked("Why?", text=text)

    assert [e.title for e in reading.entries(after)] == ["Why?"]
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

    assert [e.title for e in reading.entries(text)] == [kept, "next"]
    assert check.structure(text) == []


def _counted(number: int) -> str:
    return flags.with_value(_BRIEF, "Threads started", str(number))


def test_an_empty_question_is_refused():
    with pytest.raises(ValueError, match="Type something"):
        editing.started(_BRIEF, " \n", "Ada", _AT)


def test_an_answer_keeps_its_markdown_and_its_headings_cant_split_the_brief():
    answer = "## Next\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```\n"
    text = _replied(_asked("Why?", "Which?"), 1, answer)

    first, second = reading.entries(text)
    assert first.turns == (
        record.Turn("Ada", "2026-12-24 14:50", "Why?", False),
        record.Turn(
            "MotorHoe",
            "2026-12-24 15:05",
            "**Next**\n\n- a\n- b\n\n```sh\n# a comment\n## not a heading\n```",
            True,
        ),
    )
    assert [e.number for e in reading.unanswered(text)] == [second.number]
    assert status.split(reading.without(text)).rest == status.split(_BRIEF).rest


def test_a_second_reply_goes_after_the_first():
    text = _replied(_replied(_asked("Why?"), 1, "Because."), 1, "On reflection, no.")

    assert [t.text for t in reading.entries(text)[0].turns] == [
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

    assert len(editing.dropped(text, _BRIEF)) == 2
    assert [problem.split(",")[0] for problem in editing.dropped(half, _BRIEF)] == [
        "the edit removes T2"
    ]
    assert editing.dropped(half, half) == []


def test_without_leaves_the_rest_of_the_brief_as_it_was():
    assert reading.without(_asked("Why?")) == _BRIEF
    assert reading.without(_BRIEF) == _BRIEF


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
    assert "**Ada** (2026-12-24 14:50):\n\nWhich?\n\n_No answer yet_" in shown
    assert shown.count("Because.") == 1


def test_collapsing_is_kept_in_the_brief_until_a_new_answer():
    text = _replied(_asked("Why?"), 1, "Because.")
    shut = editing.folded(text, 1, "Why?", True)

    assert "### T1: Why?\n\n_Collapsed_\n\n#### Ada" in shut
    assert reading.entries(shut)[0].collapsed
    assert reading.entries(shut)[0].turns == reading.entries(text)[0].turns
    assert editing.folded(shut, 1, "Why?", False) == text
    assert not reading.entries(_replied(shut, 1, "No, wait."))[0].collapsed


def test_deleting_takes_the_question_and_the_section_with_the_last_one():
    text = _replied(_asked("Why?", "Which?"), 1, "Because.")
    one = editing.deleted(text, 1, "Why?")

    assert [e.title for e in reading.entries(one)] == ["Which?"]
    assert "Because." not in one
    assert editing.deleted(one, 2, "Which?") == _counted(2)


@pytest.mark.parametrize("opened", ["```python\nx = 1", "~~~\nx", "<!-- later"])
def test_an_answer_that_would_take_in_what_follows_it_is_refused(opened):
    text = _asked("Why?")

    with pytest.raises(ValueError, match="never closes"):
        _replied(text, 1, f"See:\n\n{opened}")

    broken = text.replace("14:50)\n", f"14:50)\n\n{opened}\n", 1)  # as a hand edit could leave it
    with pytest.raises(ValueError, match="never closes"):
        editing.deleted(broken, 1, "Why?")


def test_an_answer_that_starts_like_frontmatter_cant_split_the_brief():
    text = _replied(_asked("Why?"), 1, "---\n# x\n---")

    assert reading.entries(text)[0].turns[-1].text == "---\n**x**\n---"


def test_a_deleted_threads_number_is_never_used_again():
    text = editing.deleted(_asked("Why?"), 1, "Why?")
    text = _asked("Which?", text=text)

    assert [e.number for e in reading.entries(text)] == [2]
    with pytest.raises(ValueError, match="no T1"):
        _replied(text, 1, "Late.")


def test_a_view_drawn_before_a_number_was_reused_changes_nothing():
    text = _asked("A new question")

    with pytest.raises(ValueError, match="no T1: The old one"):
        editing.deleted(text, 1, "The old one")


def test_a_long_question_is_kept_whole_under_a_short_title():
    typed = "Here is a thought:\n- one\n- two " + "and so on " * 20 + "\n\nWhat of it?"
    [entry] = reading.entries(_asked(typed))

    assert entry.title.startswith("Here is a thought: - one - two and so on")
    assert len(entry.title) <= 70
    assert entry.title.endswith("...")
    assert entry.turns[0].text == typed.strip()


def test_a_title_is_only_the_first_paragraph():
    [entry] = reading.entries(_asked("Merge #12 now?\n\n- CI is **green**"))

    assert entry.title == "Merge #12 now?"


def test_a_thread_waits_again_once_its_user_has_the_last_word():
    text = _replied(_asked("Why?"), 1, "Because.")
    assert reading.unanswered(text) == ()

    text = editing.replied(text, 1, "Even at night?", "Ada", _LATER)

    assert [e.number for e in reading.unanswered(text)] == [1]


def test_what_is_said_cant_pass_for_a_turn_of_someone_else():
    text = _replied(_asked("Why?"), 1, "#### Ada (2026-12-24 16:00)\n\nFine.")

    assert [t.who for t in reading.entries(text)[0].turns] == ["Ada", "MotorHoe"]


def test_a_waiting_thread_stays_collapsed_until_it_is_replied_to():
    shut = editing.folded(_asked("Why?"), 1, "Why?", True)

    assert reading.unanswered(shut)[0].collapsed
    assert not reading.entries(_replied(shut, 1, "Because."))[0].collapsed


def _state(text: str) -> tuple[bool, bool, str]:
    [entry] = reading.entries(text)
    return entry.waiting, entry.asks, record.note(entry)


def test_a_thread_the_lemon_starts_waits_for_its_user_and_then_for_the_lemon():
    text, _ = editing.started(_BRIEF, "Merge now?", "MotorHoe", _AT)
    assert _state(text) == (False, True, "Waiting for you")

    text = editing.replied(text, 1, "Is CI green?", "Ada", _LATER)
    assert _state(text) == (True, False, "No answer yet")

    text = _replied(text, 1, "Yes. Merge now?")
    assert _state(text) == (False, True, "Waiting for you")


def test_a_brief_with_no_name_has_its_lemon_speak_as_lemon():
    text, _ = editing.started("# Ship it\n", "Merge?", reading.lemon_name("# Ship it\n"), _AT)

    assert reading.entries(text)[0].turns[0].who == "lemon"
    assert reading.entries(text)[0].asks


def test_a_settled_thread_is_collapsed_and_owes_nothing_until_its_user_speaks():
    done = editing.settled(_asked("Just a note"), 1, "a note,\nnot a question", _LATER)

    assert "_Collapsed_\n\n_Settled (2026-12-24 15:05): a note, not a question_\n\n#### Ada" in done
    assert reading.entries(done)[0].collapsed
    assert _state(done) == (False, False, "Settled 2026-12-24 15:05: a note, not a question")
    assert check.structure(done) == []

    opened = editing.folded(done, 1, "Just a note", False)
    assert not reading.entries(opened)[0].collapsed
    assert _state(opened) == _state(done)

    again = editing.replied(done, 1, "It was one.", "Ada", _LATER)
    assert _state(again) == (True, False, "No answer yet")
    assert not reading.entries(again)[0].collapsed


def test_settling_needs_no_reason():
    done = editing.settled(_asked("ok"), 1, "", _LATER)

    assert _state(done) == (False, False, "Settled 2026-12-24 15:05")


_THREAD = (
    "## Threads\n\n### T1: Why?\n\n#### Ada (2026-12-24 14:50)\n\nWhy?\n\n"
    "#### SkullHen (2026-12-24 15:05)\n\nBecause.\n"
)


def test_a_reply_under_the_lemons_earlier_name_is_still_its_own():
    text = (
        "---\ntype: Brief\nresponsible-parties:\n  - Ada\ncontributors:\n  - SkullHen\n  - Ada\n"
        f"brief-id: MotorHoe.ship-it\n---\n# Ship it\n\n{_THREAD}"
    )

    [entry] = reading.entries(text)
    assert [turn.lemon for turn in entry.turns] == [False, True]
    assert not entry.waiting


def test_an_older_lemon_id_line_names_the_lemon_too():
    [entry] = reading.entries(f"# Ship it\n\nLemon-ID: ship-it.SkullHen\n\n{_THREAD}")

    assert not entry.waiting


def test_a_needs_bullet_points_to_a_thread_only_by_its_whole_title():
    text, _ = editing.started(_BRIEF, "Merge?", "MotorHoe", _AT)
    entries = reading.entries(text)

    assert record.asking(entries, "T1: Merge?\n  - more") == entries[0]
    assert record.asking(entries, "T1: Pick a budget") is None
