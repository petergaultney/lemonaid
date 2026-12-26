import datetime as dt
import json
import os

from lemonaid.usage import hourly

_NOW = 1_800_000_000.0  # some Wednesday
_HOUR = _NOW // 3600 * 3600 - 2 * 86400


def _claude_line(message_id: str, at: float, output: int) -> str:
    stamp = dt.datetime.fromtimestamp(at, dt.UTC).isoformat()
    usage = {"input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": output}
    return json.dumps(
        {"type": "assistant", "timestamp": stamp, "message": {"id": message_id, "usage": usage}}
    )


def _codex_line(at: float, total: int = 101) -> str:
    stamp = dt.datetime.fromtimestamp(at, dt.UTC).isoformat()
    last = {"input_tokens": 100, "cached_input_tokens": 90, "output_tokens": 1}
    info = {"last_token_usage": last, "total_token_usage": {"total_tokens": total}}
    return json.dumps({"timestamp": stamp, "payload": {"type": "token_count", "info": info}})


def _dirs(tmp_path):
    claude, codex = tmp_path / "projects" / "p", tmp_path / "sessions"
    claude.mkdir(parents=True)
    codex.mkdir()
    return claude, codex


def test_each_call_counts_once_by_weighted_tokens(tmp_path):
    claude, codex = _dirs(tmp_path)
    line = _claude_line("m1", _HOUR + 60, 2)
    (claude / "a.jsonl").write_text(f"{line}\n{line}\n")
    (claude / "fork.jsonl").write_text(f"{line}\n")  # a fork copies the call
    repeated = _codex_line(_HOUR + 120)  # Codex repeats an event when only its limits change
    later_repeat = _codex_line(_HOUR + 3600 + 120)  # the same running total, an hour on
    (codex / "s.jsonl").write_text(f"{repeated}\n{repeated}\n{later_repeat}\n")
    (codex / "fork.jsonl").write_text(f"{repeated}\n")

    _, found = hourly.hours(
        tmp_path / "hourly.json", [hourly.claude(claude.parent), hourly.codex(codex)], _NOW
    )

    assert found["claude"] == {int(_HOUR): 10 + 0.1 * 100 + 5 * 2}
    assert found["codex"] == {int(_HOUR): 10 + 0.1 * 90 + 8 * 1}


def test_the_cache_is_reused_the_same_day_and_keeps_hours_whose_files_are_gone(tmp_path):
    claude, codex = _dirs(tmp_path)
    old = claude / "old.jsonl"
    old.write_text(_claude_line("m1", _HOUR, 2) + "\n")
    os.utime(old, (_HOUR + 60, _HOUR + 60))
    cache = tmp_path / "hourly.json"
    hourly.hours(cache, [hourly.claude(claude.parent), hourly.codex(codex)], _NOW)
    old.unlink()  # cleaned up, as Claude Code does after 30 days

    new = claude / "new.jsonl"
    new.write_text(_claude_line("m2", _NOW + 86400, 2) + "\n")
    os.utime(new, (_NOW + 86400 + 60, _NOW + 86400 + 60))
    _, same_day = hourly.hours(
        cache, [hourly.claude(claude.parent), hourly.codex(codex)], _NOW + 60
    )
    _, next_day = hourly.hours(
        cache, [hourly.claude(claude.parent), hourly.codex(codex)], _NOW + 2 * 86400
    )

    assert list(same_day["claude"]) == [int(_HOUR)]
    assert sorted(next_day["claude"]) == [int(_HOUR), int((_NOW + 86400) // 3600 * 3600)]


def test_a_codex_repeat_after_a_rebuild_is_not_a_new_call(tmp_path):
    claude, codex = _dirs(tmp_path)
    session = codex / "s.jsonl"
    session.write_text(_codex_line(_HOUR) + "\n")
    cache = tmp_path / "hourly.json"
    hourly.hours(cache, [hourly.claude(claude.parent), hourly.codex(codex)], _NOW)

    with session.open("a") as f:
        f.write(_codex_line(_NOW + 86400) + "\n")
    os.utime(session, (_NOW + 86400 + 60, _NOW + 86400 + 60))
    _, found = hourly.hours(
        cache, [hourly.claude(claude.parent), hourly.codex(codex)], _NOW + 2 * 86400
    )

    assert list(found["codex"]) == [int(_HOUR)]
