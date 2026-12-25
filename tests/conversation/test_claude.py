"""A Claude transcript read as a conversation: typed input is the user's, other input isn't."""

import json

import pytest

from lemonaid.conversation import claude, entry


def _write(path, *records):
    path.write_text("".join(json.dumps(record) + "\n" for record in records))


def test_read_sorts_user_lemon_tool_and_other_input(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        {
            "type": "user",
            "timestamp": "t1",
            "origin": {"kind": "human"},
            "message": {"content": "look at the deck"},
        },
        {
            "type": "assistant",
            "timestamp": "t2",
            "message": {
                "content": [
                    {"type": "thinking", "thinking": "hmm"},
                    {"type": "text", "text": "Looking."},
                    {"type": "tool_use", "name": "Bash", "input": {"command": "ls\n-la"}},
                ]
            },
        },
        {
            "type": "user",
            "timestamp": "t3",
            "message": {"content": [{"type": "tool_result", "content": "x"}]},
        },
        {
            "type": "user",
            "timestamp": "t4",
            "isMeta": True,  # as lemonaid's peer deliveries are
            "origin": {"kind": "peer", "name": "lemonaid", "body": "PR merged"},
            "message": {"content": "<wrapped>PR merged</wrapped>"},
        },
        {"type": "user", "isMeta": True, "message": {"content": "caveat"}},
        {"type": "custom-title", "title": "x"},
    )

    assert claude.read(transcript, 10) == [
        entry.Entry(entry.USER, "look at the deck", "t1"),
        entry.Entry(entry.LEMON, "Looking.", "t2"),
        entry.Entry(entry.TOOL, "Bash: ls -la", "t2"),
        entry.Entry(entry.OTHER, "PR merged", "t4", "lemonaid"),
    ]


def test_read_keeps_the_newest(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        *(
            {"type": "user", "origin": {"kind": "human"}, "message": {"content": str(n)}}
            for n in range(5)
        ),
    )

    assert [each.text for each in claude.read(transcript, 2)] == ["3", "4"]


def test_a_missing_transcript_reads_as_empty(tmp_path):
    assert claude.read(tmp_path / "gone.jsonl", 10) == []


def test_a_compaction_summary_is_its_own_kind_of_entry(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"},
        {
            "type": "user",
            "timestamp": "t1",
            "isCompactSummary": True,
            "message": {"content": "This session is being continued..."},
        },
    )

    assert claude.read(transcript, 10) == [
        entry.Entry(entry.COMPACTED, "This session is being continued...", "t1"),
    ]


def _slash_read(tmp_path, content):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        {
            "type": "user",
            "timestamp": "t1",
            "origin": {"kind": "human"},
            "message": {"content": content},
        },
    )
    return claude.read(transcript, 10)


def test_slash_command_shows_once(tmp_path):
    assert _slash_read(
        tmp_path, "<command-message>brief</command-message>\n<command-name>/brief</command-name>"
    ) == [entry.Entry(entry.USER, "/brief", "t1")]


def test_slash_command_keeps_its_arguments(tmp_path):
    assert _slash_read(
        tmp_path,
        "<command-message>loop</command-message>\n<command-name>/loop</command-name>\n"
        "<command-args>5m /foo</command-args>",
    ) == [entry.Entry(entry.USER, "/loop 5m /foo", "t1")]


def test_slash_command_recorded_with_its_name_first_shows_once(tmp_path):
    assert _slash_read(
        tmp_path,
        "<command-name>/model</command-name>\n<command-message>model</command-message>\n"
        "<command-args></command-args>",
    ) == [entry.Entry(entry.USER, "/model", "t1")]


def test_a_lone_command_name_tag_in_prose_is_left_alone(tmp_path):
    prose = "Explain <command-name>foo</command-name> please"

    assert _slash_read(tmp_path, prose) == [entry.Entry(entry.USER, prose, "t1")]


@pytest.mark.parametrize(
    "text",
    [
        "<command-message>x</command-message><command-name></command-name>",
        "<command-name></command-name><command-message>x</command-message>",
    ],
)
def test_a_command_with_an_empty_name_shows_nothing_and_does_not_fail(tmp_path, text):
    assert _slash_read(tmp_path, text) == []


def _queued(prompt, kind):
    return {
        "type": "attachment",
        "timestamp": "t1",
        "attachment": {"type": "queued_command", "prompt": prompt, "origin": {"kind": kind}},
    }


def test_read_shows_a_message_typed_while_the_lemon_was_working_as_the_users(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(transcript, _queued("what's a gap record do?", "human"), _queued("mail", "peer"))

    assert [(each.role, each.text) for each in claude.read(transcript, 10)] == [
        (entry.USER, "what's a gap record do?")
    ]


def _send(id, files):
    return {
        "type": "assistant",
        "timestamp": "t1",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "id": id,
                    "name": "SendUserFile",
                    "input": {"files": files, "caption": "the shot"},
                }
            ]
        },
    }


def _result(id, text, is_error=False):
    block = {"type": "tool_result", "tool_use_id": id, "content": text, "is_error": is_error}
    return {"type": "user", "timestamp": "t2", "message": {"content": [block]}}


def test_a_file_the_lemon_sent_its_user_is_a_message_naming_its_path(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        _send("toolu_9", ["/tmp/a.png", "rel.png"]),
        _result("toolu_9", "2 files delivered to user."),
    )

    assert claude.read(transcript, 10) == [
        entry.Entry(entry.LEMON, "the shot", "t1", given=("/tmp/a.png",), call="toolu_9")
    ]


def test_a_send_that_is_pending_or_denied_gives_no_file(tmp_path):
    transcript = tmp_path / "s.jsonl"
    _write(
        transcript,
        _send("toolu_1", ["/tmp/a.png"]),
        _send("toolu_2", ["/tmp/b.png"]),
        _result("toolu_2", "denied", is_error=True),
    )

    assert all(not each.given for each in claude.read(transcript, 10))
