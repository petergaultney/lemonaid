import json

import pytest

from lemonaid.harness.models import Model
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


def test_model_offers_the_models_claude_lists_and_which_lack_auto_mode():
    reply = {
        "commands": [{"name": "model", "description": "Set the model", "argumentHint": "<model>"}],
        "models": [
            {
                "value": "opus",
                "resolvedModel": "claude-opus-5-6",
                "displayName": "Opus 5.6",
                "description": "For complex work",
                "supportsAutoMode": True,
            },
            {"value": "claude-haiku-4-5", "displayName": "Haiku 4.5", "description": "Fastest"},
        ],
    }
    line = json.dumps({"type": "control_response", "response": {"response": reply}})

    [found] = claude.commands([line], {})

    assert found.choices == (
        Model("opus", "Opus 5.6", "For complex work", "claude-opus-5-6"),
        Model("claude-haiku-4-5", "Haiku 4.5", "Fastest (no auto mode)"),
    )
