"""Lines of a conversation, whichever harness recorded them."""

import json

from lemonaid.conversation import entry


def test_newest_counts_messages_and_keeps_the_tool_calls_among_them():
    found = [
        entry.Entry(entry.USER, "first", ""),
        entry.Entry(entry.TOOL, "ls", ""),
        entry.Entry(entry.LEMON, "second", ""),
        entry.Entry(entry.TOOL, "make", ""),
        entry.Entry(entry.TOOL, "make test", ""),
        entry.Entry(entry.OTHER, "third", "", "mail"),
    ]

    assert [each.text for each in entry.newest(found, 2)] == [
        "second",
        "make",
        "make test",
        "third",
    ]
    assert entry.newest(found, 5) == found


def test_read_tail_reaches_back_past_records_bigger_than_the_first_window(tmp_path):
    lines = [json.dumps({"text": f"message {n}", "pad": "x" * (1024 * 1024)}) for n in range(6)]
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(lines) + "\n")

    found = entry.read_tail(
        path,
        lambda records: (entry.Entry(entry.LEMON, r["text"], "") for r in records),
        4,
    )

    assert [each.text for each in found] == [f"message {n}" for n in range(2, 6)]


def test_read_tail_never_reads_a_window_bigger_than_the_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(entry, "_TAIL", 10)
    monkeypatch.setattr(entry, "_MAX_TAIL", 64)
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps({"n": n}) for n in range(100)) + "\n")
    sizes: list[int] = []
    real = entry.tail_records

    def spy(p, size):
        sizes.append(size)
        return real(p, size)

    monkeypatch.setattr(entry, "tail_records", spy)

    entry.read_tail(
        path, lambda records: (entry.Entry(entry.LEMON, "x", "") for _ in records), 10**6
    )

    assert sizes == [10, 40, 64]
