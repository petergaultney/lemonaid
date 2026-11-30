import json

import pytest

from lemonaid.rules import commands


def _item(**payload) -> dict:
    return {"type": "response_item", "payload": payload}


@pytest.mark.parametrize(
    "entry",
    [
        _item(
            type="custom_tool_call",
            name="exec",
            input='text(await tools.exec_command({cmd:"git push"}));',
        ),
        _item(type="function_call", name="exec_command", arguments=json.dumps({"cmd": "git push"})),
        _item(
            type="function_call",
            name="shell",
            arguments=json.dumps({"command": ["git", "push"]}),
        ),
        _item(
            type="function_call",
            name="shell_command",
            arguments=json.dumps({"command": "git push"}),
        ),
        _item(type="local_shell_call", action={"type": "exec", "command": ["git", "push"]}),
    ],
)
def test_each_way_codex_records_a_shell_call(entry):
    [command] = commands.codex(entry)

    assert "git push" in command


def test_other_calls_and_entries_hold_no_command():
    entries = [
        _item(type="function_call", name="sleep", arguments=json.dumps({"duration_ms": 10})),
        _item(type="function_call", name="shell", arguments="{not json"),
        _item(type="message", role="assistant", content=[]),
        {"type": "event_msg", "payload": {"type": "task_complete"}},
    ]

    assert [list(commands.codex(entry)) for entry in entries] == [[], [], [], []]
