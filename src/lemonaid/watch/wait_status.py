"""`lemonaid watch --self --status`: whether a watcher runs, and how batches reach the lemon."""

from pathlib import Path

from . import harness_scouts, pr_roles, push_scout, scout_failures, scout_roster, wait_state


def report(lemon_id: str, channel: str, brief: Path) -> int:
    """0 when a watcher runs. Also names the role each PR in *brief* wakes the lemon as."""
    failure = scout_failures.failing(lemon_id) if scout_roster.read(lemon_id) else None
    running = wait_state.is_armed(lemon_id) and failure is None
    lines = [
        f"push scout failing: {scout_failures.describe(failure)}; the scout host keeps retrying"
        if failure
        else ("push scout running" if push_scout.running(lemon_id) else "watcher running")
        if running
        else f"watcher deaf: it holds its lock but has not polled for "
        f"{wait_state.silent_for(lemon_id):.0f}s; `lemonaid watch --self --push` replaces it"
        if wait_state.deaf(lemon_id)
        else "no watcher running"
    ]
    kind, session = harness_scouts.of(channel)
    if found := kind.status(session, lemon_id):
        lines.insert(0 if found.loud else 1, found.line)
    print("\n".join([*lines, *pr_roles.status(brief, lemon_id)]))
    return 0 if running else 1
