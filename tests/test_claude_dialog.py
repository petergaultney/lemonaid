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
# as Claude Code 2.1.330 draws them
RULE = chr(0x2500) * 40
BAR = chr(0x2502)  # beside each line of a question
Q_SECRET = Question(
    "Should I open an infra PR for the secret?",
    "Prod secret",
    (("Open the PR", ""), ("Keep asking", "")),
    False,
)
CAPITALIZED = f"""\
{RULE}
 \u2610 Prod secret

{BAR} Should I open an infra PR
{BAR} for the secret?

{MARK} 1. Open the PR
     Add a password
  2. Keep asking
     Leave the plan as it is
  3. Type something.
{RULE}
  4. Chat about this

Enter to select · ↑/↓ to navigate · Esc to cancel
"""
CAPITALIZED_MULTI = f"""\
{RULE}
←  \u2610 Pets  ✔ Submit  →
Which pets?
{MARK} 1. [ ] Cat
  2. [ ] Dog
  3. [ ] Fish
  4. [ ] Type something
     Submit
{RULE}
  5. Chat about this
Enter to select · ↑/↓ to navigate · Esc to cancel
"""
BARE_SUBMIT = f"""\
{RULE}
←  \u2612 Pets  ✔ Submit  →

Review your answers

 \u25cf Which pets?
   → Cat

{MARK} 1. Submit answers
  2. Cancel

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


def test_a_dialog_with_chat_about_this_under_its_own_rule_is_read():
    assert dialog.ready(CAPITALIZED, Q_SECRET) == ""
    assert dialog.ready(CAPITALIZED_MULTI, Q_PETS) == ""


def test_a_submit_tab_without_a_footer_is_read():
    assert dialog.ready(BARE_SUBMIT, None) == ""
    assert "doesn't show the question dialog" in dialog.ready(
        BARE_SUBMIT + "something printed below\n", None
    )


def test_a_multi_select_dialog_whose_cursor_has_moved_gets_no_keys():
    moved = CAPITALIZED_MULTI.replace(f"{MARK} 1.", "  1.").replace("  2. [", f"{MARK} 2. [")

    assert "partly answered" in dialog.ready(moved, Q_PETS)
    assert dialog.still(moved, Q_PETS) == ""


def test_a_selected_cancel_is_refused_whatever_is_printed_above_it():
    cancel = BARE_SUBMIT.replace(f"{MARK} 1.", "  1.").replace("  2. Cancel", f"{MARK} 2. Cancel")

    assert "selected" in dialog.ready(SUBMIT + cancel, None)
    assert "selected" in dialog.ready(cancel.replace("→ Cat", "→ Esc to cancel"), None)


def test_a_selected_chat_about_this_stops_the_keys():
    chatting = CAPITALIZED_MULTI.replace(f"{MARK} 1.", "  1.").replace(
        "  5. Chat", f"{MARK} 5. Chat"
    )

    assert "Chat about this" in dialog.still(chatting, Q_PETS)
