import json

import pytest

from lemonaid.slash import claude
from lemonaid.slash.entry import Command


def _answer(*commands: dict) -> list[str]:
    return [
        json.dumps({"type": "system", "subtype": "hook_started"}),
        json.dumps(
            {
                "type": "control_response",
                "response": {"subtype": "success", "response": {"commands": list(commands)}},
            }
        ),
    ]


def test_commands_keep_hints_and_notes_and_leave_out_internal_and_retired_ones():
    found = claude.commands(
        _answer(
            {"name": "compact", "description": "Free up context", "argumentHint": "<how>"},
            {"name": "context", "description": "Show context usage", "argumentHint": ""},
            {"name": "__remote-workflow", "description": "internal"},
            {"name": "agents", "description": "(removed) Ask Claude to manage subagents"},
            {"name": "extra-usage", "description": "Renamed to /usage-credits"},
        ),
        {"context": "shows only in the terminal"},
    )

    assert found == [
        Command("/compact", "<how>", "Free up context"),
        Command("/context", "", "Show context usage", "shows only in the terminal"),
    ]


def test_commands_without_an_answer_raise():
    with pytest.raises(ValueError):
        claude.commands(["not json", json.dumps({"type": "system"})], {})
