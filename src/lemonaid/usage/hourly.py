"""Usage per hour for each harness, read from Claude and Codex transcripts and kept in a cache.

Usage is tokens weighted by their relative API price, so cache reads count for little and output
for a lot. The cache keeps its own hours, so the history outlives Claude Code's transcript cleanup
(30 days by default). It is rebuilt at most once a day: transcripts changed since the last build
are read again, and their hours replace the cached ones from that point on.
"""

import dataclasses
import datetime as dt
import json
import os
import tempfile
import time
from collections import Counter, abc
from pathlib import Path

from ..log import get_logger

_log = get_logger("usage.hourly")

_KEEP_S = 7 * 86400 * 26
_LOCK_STALE_S = 600
_REREAD_MARGIN_S = 3600

Hours = dict[str, dict[int, float]]  # harness -> hour start (epoch seconds) -> usage


def _epoch(timestamp: str) -> float:
    return dt.datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()


def _claude_calls(path: Path, seen: set[str]) -> abc.Iterator[tuple[float, float]]:
    """One (time, usage) per API call. A call spans several transcript lines, and resumed or
    forked sessions copy earlier calls into new files, so calls are counted once by message id."""
    with path.open("rb") as f:
        for line in f:
            if b'"usage"' not in line or b'"assistant"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue

            message = entry.get("message") or {}
            usage, key = message.get("usage"), message.get("id") or entry.get("requestId")
            if not isinstance(usage, dict) or not entry.get("timestamp") or not key or key in seen:
                continue

            seen.add(key)
            yield (
                _epoch(entry["timestamp"]),
                usage.get("input_tokens", 0)
                + 1.25 * usage.get("cache_creation_input_tokens", 0)
                + 0.1 * usage.get("cache_read_input_tokens", 0)
                + 5 * usage.get("output_tokens", 0),
            )


def _codex_calls(path: Path, seen: set[str]) -> abc.Iterator[tuple[float, float]]:
    """Codex repeats a turn's usage event, for example when only the rate limits changed, so a
    call counts only when the session's running total moves. A forked session copies earlier
    events, so an event counts once by its time and running total. The whole file is read even
    when only recent hours are wanted, so the first recent event is compared with the one before."""
    previous = None
    with path.open("rb") as f:
        for line in f:
            if b'"token_count"' not in line:
                continue
            try:
                entry = json.loads(line)
                info = entry["payload"]["info"]
                last, total = info["last_token_usage"], info.get("total_token_usage")
            except (ValueError, KeyError, TypeError):
                continue

            key = f"{entry['timestamp']} {json.dumps(total, sort_keys=True)}"
            if total is not None and (total == previous or key in seen):
                previous = total
                continue

            previous = total
            seen.add(key)
            cached = last.get("cached_input_tokens", 0)
            yield (
                _epoch(entry["timestamp"]),
                last.get("input_tokens", 0)
                - cached
                + 0.1 * cached
                + 8 * last.get("output_tokens", 0),
            )


def _changed_since(roots: abc.Iterable[Path], since: float) -> abc.Iterator[Path]:
    for root in roots:
        for path in root.rglob("*.jsonl") if root.is_dir() else ():
            try:
                if path.stat().st_mtime >= since:
                    yield path
            except OSError:
                continue


@dataclasses.dataclass(frozen=True)
class Source:
    """One harness's transcripts."""

    harness: str
    roots: abc.Sequence[Path]
    calls: abc.Callable[[Path, set[str]], abc.Iterator[tuple[float, float]]]
    """One (time, usage) per API call in a transcript that isn't among those already seen."""


def claude(*roots: Path) -> Source:
    return Source("claude", roots, _claude_calls)


def codex(*roots: Path) -> Source:
    return Source("codex", roots, _codex_calls)


def _read(source: Source, since: float) -> dict[int, float]:
    totals: Counter[int] = Counter()
    seen: set[str] = set()
    for path in _changed_since(source.roots, since):
        for at, usage in source.calls(path, seen):
            if at >= since:
                totals[int(at // 3600 * 3600)] += usage
    return dict(totals)


def _load(cache: Path) -> tuple[float, Hours]:
    if not cache.exists():
        return 0, {}

    data = json.loads(cache.read_text())

    return data["built_at"], {
        harness: {int(hour): usage for hour, usage in hours.items()}
        for harness, hours in data["hours"].items()
    }


def _save(cache: Path, built_at: float, hours: Hours) -> None:
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=cache.parent, delete=False) as tmp:
        json.dump({"built_at": built_at, "hours": hours}, tmp)
    os.replace(tmp.name, cache)


def _merge(old: Hours, new: Hours, since: float, keep_after: float) -> Hours:
    return {
        harness: {
            **{h: u for h, u in old.get(harness, {}).items() if keep_after <= h < since},
            **new.get(harness, {}),
        }
        for harness in {*old, *new}
    }


def _start_of_today(now: float) -> float:
    return dt.datetime.combine(dt.date.fromtimestamp(now), dt.time()).timestamp()


def _locked(lock: Path, now: float) -> bool:
    """Take the rebuild lock, or report that another process holds a fresh one."""
    try:
        if lock.exists() and now - lock.stat().st_mtime > _LOCK_STALE_S:
            lock.unlink()
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        return True

    return False


def hours(cache: Path, sources: abc.Iterable[Source], now: float) -> tuple[float, Hours]:
    """When the cache was built, and its hours, which hold all usage before then (the last one
    partly). Rebuilt first if it was last built before today; while another process rebuilds,
    the cache as it stands."""
    built_at, cached = _load(cache)
    if built_at >= _start_of_today(now):
        return built_at, cached

    lock = cache.with_suffix(".lock")
    cache.parent.mkdir(parents=True, exist_ok=True)
    if _locked(lock, now):
        return built_at, cached

    try:
        started = time.monotonic()
        since = max(0, built_at - _REREAD_MARGIN_S) // 3600 * 3600
        found = {source.harness: _read(source, since) for source in sources}
        merged = _merge(cached, found, since, now - _KEEP_S)
        _save(cache, now, merged)
        _log.info("rebuilt hourly usage in %.1fs", time.monotonic() - started)
    finally:
        lock.unlink(missing_ok=True)

    return now, merged
