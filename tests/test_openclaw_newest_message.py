"""When an OpenClaw conversation's newest message was written, from its `chat.history`."""

import pytest

from lemonaid.conversation import openclaw
from lemonaid.harness.openclaw import gateway


def _history(monkeypatch, messages: list[dict]) -> None:
    monkeypatch.setattr(gateway, "call", lambda *_args, **_kwargs: {"messages": messages})


def test_the_newest_message_is_the_newest_either_side_wrote(monkeypatch):
    _history(
        monkeypatch,
        [
            {"role": "user", "content": "how's it going?", "timestamp": 1_000_000},
            {
                "role": "assistant",
                "content": [{"type": "text", "text": "Fine."}],
                "timestamp": 2_000_000,
            },
            {
                "role": "assistant",
                "content": [{"type": "text", "text": "Daily report"}],
                "timestamp": 9_000_000,
                "__openclaw": {"idempotencyKey": "cron-direct-delivery:v1:cron:x"},
            },
        ],
    )

    assert openclaw.newest_message_at("agent:main:signal:direct:uuid:abc", "openclaw", 0) == 9_000


def test_tool_calls_compactions_and_heartbeats_are_no_message(monkeypatch):
    _history(
        monkeypatch,
        [
            {"role": "user", "content": "hi", "timestamp": 1_000_000},
            {
                "role": "assistant",
                "content": [{"type": "toolCall", "name": "exec"}],
                "timestamp": 5_000_000,
            },
            {
                "role": "toolResult",
                "content": [{"type": "text", "text": "ok"}],
                "timestamp": 6_000_000,
            },
            {"role": "custom", "content": "compacted", "timestamp": 7_000_000},
        ],
    )

    assert openclaw.newest_message_at("agent:main:main", "openclaw", 0) == 1_000


def test_a_conversation_with_no_messages_has_no_newest(monkeypatch):
    _history(monkeypatch, [])

    assert openclaw.newest_message_at("agent:main:main", "openclaw", 0) == 0.0


def _tool(at_ms: int) -> dict:
    return {"role": "toolResult", "content": [{"type": "text", "text": "ok"}], "timestamp": at_ms}


def _paged(monkeypatch, records: list[dict], asked: list[int]) -> None:
    """*records* oldest first, served newest first a page at a time, as `chat.history` does."""

    def call(_cli, _method, params, _timeout, **_kwargs):
        asked.append(params["offset"])
        end = len(records) - params["offset"]
        start = max(0, end - params["limit"])
        return {"messages": records[start:end], "hasMore": start > 0}

    monkeypatch.setattr(gateway, "call", call)


def test_a_message_behind_a_page_of_tool_records_is_found(monkeypatch):
    report = {
        "role": "assistant",
        "content": [{"type": "text", "text": "Daily report"}],
        "timestamp": 9_000,
    }
    asked: list[int] = []
    _paged(monkeypatch, [report] + [_tool(10_000 + i) for i in range(250)], asked)

    assert openclaw.newest_message_at("agent:main:main", "openclaw", 1) == 9
    assert len(asked) == 2


def test_reading_stops_at_records_older_than_since(monkeypatch):
    asked: list[int] = []
    old = {"role": "user", "content": "hi", "timestamp": 1_000_000}
    _paged(monkeypatch, [old] + [_tool(5_000_000 + i * 1000) for i in range(1000)], asked)

    assert openclaw.newest_message_at("agent:main:main", "openclaw", 5_700) == 0.0
    assert len(asked) == 2


def test_history_all_tool_records_back_past_the_cap_is_unread(monkeypatch):
    _paged(monkeypatch, [_tool(10_000 + i) for i in range(5000)], [])

    with pytest.raises(OSError):
        openclaw.newest_message_at("agent:main:main", "openclaw", 1)
