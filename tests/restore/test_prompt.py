"""The prompt a restored lemon starts with."""

from pathlib import Path

from lemonaid.restore import prompt

_BRIEF = Path("/briefs/task.md")
_TEXT = """\
# the task

Status: waiting

## Waiters
- `lemonaid mailbox watch --self`
- `lemonaid watch doc --wait /vault/design.md --me 'Author (QuickOdd)' --once`
"""


def test_a_claude_lemon_rearms_every_waiter_its_brief_lists():
    text = prompt.rearm(_BRIEF, _TEXT, mail_by_service=False)

    assert str(_BRIEF) in text
    assert "`lemonaid mailbox watch --self`" in text
    assert "`lemonaid watch doc --wait /vault/design.md" in text
    assert "\n" not in text  # typed into a composer


def test_a_codex_lemon_has_no_mailbox_waiter_to_rearm():
    text = prompt.rearm(_BRIEF, _TEXT, mail_by_service=True)

    assert "inbox watch" not in text
    assert "lemonaid watch doc" in text


def test_a_brief_that_lists_nothing_gets_no_prompt():
    assert prompt.rearm(_BRIEF, "# the task\n\n## Waiters\n", mail_by_service=False) == ""


def test_a_codex_brief_with_only_a_mailbox_waiter_gets_no_prompt():
    only_inbox = "# the task\n\n## Waiters\n- `lemonaid mailbox watch --self`\n"

    assert prompt.rearm(_BRIEF, only_inbox, mail_by_service=True) == ""


def test_dedicated_resume_keeps_codex_in_its_own_process(tmp_path):
    from lemonaid.config import Config
    from lemonaid.inbox.db import Notification
    from lemonaid.restore.launch import launch

    row = Notification(
        1, "codex:session", "", metadata={"cwd": str(tmp_path), "session_id": "session"}
    )
    normal = launch(row, Config(), "continue")
    dedicated = launch(row, Config(), "continue", dedicated=True)
    assert "--no-daemon" not in normal.line
    assert dedicated.line.count("--no-daemon") == 1
