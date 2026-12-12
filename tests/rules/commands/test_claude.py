from lemonaid.rules import commands


def _assistant(*blocks: dict, **extra) -> dict:
    return {"type": "assistant", "message": {"id": "m1", "content": list(blocks)}, **extra}


def _bash(command: str) -> dict:
    return {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": command}}


def test_each_bash_call_is_a_command():
    entry = _assistant(
        {"type": "text", "text": "Pushing now."}, _bash("git push"), _bash("git status")
    )

    assert list(commands.claude(entry)) == ["git push", "git status"]


def test_other_tools_and_entries_hold_no_command():
    read = {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/x"}}
    result = {"type": "user", "message": {"content": [{"type": "tool_result"}]}}

    assert list(commands.claude(_assistant(read))) == []
    assert list(commands.claude(result)) == []


def test_a_subagent_s_commands_are_left_out():
    assert list(commands.claude(_assistant(_bash("git push"), isSidechain=True))) == []
