"""Claude's AskUserQuestion dialog read off a terminal screen."""

from lemonaid.harness.claude import dialog
from lemonaid.harness.questions import Question

Q_COLOR = Question("Which color?", "Color", (("Red", "warm"), ("Blue", "")), False)
Q_PETS = Question("Which pets?", "Pets", (("Cat", ""), ("Dog", ""), ("Fish", "")), True)

MARK = chr(0x276F)  # Claude marks prompts and the dialog's current choice with it
DIALOG = f"""\
{MARK} Which pets? came up before
────────
  Ask  Color   Pets   Submit
  Which color?
  {MARK} 1. Red
    2. Blue
    3. Type something else
  ↑/↓ to navigate · enter to select · esc to cancel
"""
PETS_DIALOG = f"""\
────────
  Which pets?
  {MARK} 1. [ ] Cat
    2. [✔] Dog
    3. [ ] Fish
    4. [ ] Type something else
  esc to cancel
"""
SUBMIT = f"""\
────────
  Review your answers
  {MARK} 1. Submit answers
    2. Cancel
  esc to cancel
"""
ANSWERED = f"""\
⏺ Answered Claude's questions:
  ⎿  · Which color? → Red
────────
{MARK}
────────
"""


def test_the_dialog_must_show_the_question_itself_with_its_choices_unmade():
    assert dialog.ready(DIALOG, Q_COLOR) == ""
    assert "doesn't show 'Which pets?'" in dialog.ready(DIALOG, Q_PETS)
    assert "partly answered" in dialog.ready(PETS_DIALOG, Q_PETS)
    assert "other choices" in dialog.ready(DIALOG, Q_COLOR._replace(options=(("Red", ""),)))


def test_an_answered_question_or_an_empty_screen_is_no_dialog():
    assert "doesn't show the question dialog" in dialog.ready(ANSWERED, Q_COLOR)
    assert "doesn't show the question dialog" in dialog.ready("", Q_COLOR)


def test_the_submit_step_needs_submit_answers_selected():
    assert dialog.ready(SUBMIT, None) == ""
    assert "selected" in dialog.ready(
        SUBMIT.replace(f"{MARK} 1.", "  1.").replace("  2. Cancel", f"{MARK} 2. Cancel"), None
    )
    assert "selected" in dialog.ready(DIALOG, None)


def test_while_answering_the_choices_made_so_far_are_allowed_but_not_another_question():
    typed = DIALOG.replace("3. Type something else", "3. teal")

    assert dialog.still(PETS_DIALOG, Q_PETS) == ""
    assert dialog.still(typed, Q_COLOR) == ""
    assert "doesn't show 'Which color?'" in dialog.still(PETS_DIALOG, Q_COLOR)
    assert "partly answered" in dialog.ready(typed, Q_COLOR)
