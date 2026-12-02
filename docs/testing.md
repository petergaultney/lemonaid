# Testing

Run the test suite with:

```bash
uv run pytest
```

## Watcher isolation is a safety invariant

The session watcher updates and archives inbox rows. It runs in the scout host,
which every view of lemons starts. In tests, `conftest.py` replaces the host's
spawn in the test process and sets `LEMONAID_NO_SCOUT_HOST` so that `lemonaid`
subprocesses start no host either: a host would outlive the test, running its
watcher. The tmux end-to-end restore world allows hosts, because restored
lemons need their push scouts, and stops its host at teardown. It sets
`LEMONAID_NO_SESSION_WATCHER` so that host runs no watcher: its tests start one
themselves when the scenario has a view open.

A test that starts a watcher directly (`session_watcher.start`) **must stop and
join it before its fixtures are torn down**. Otherwise it can continue running
with test tmux state after the database path has reverted, and archive sessions
in the developer's real inbox. An autouse fixture fails the originating test if
any watcher thread escapes, stopping it while the isolated database and tmux
environment are still in place.

Do not work around a leaked-watcher failure by weakening an assertion, stubbing
archive writes, or resetting watcher globals. Fix the lifecycle that leaked the
thread. Any test that starts a watcher directly must stop it before returning.

## Auditing automatic archives

Every watcher decision to archive a session is logged to `/tmp/lemonaid.log`
as an `auto-archive` event. The event includes the channel, reason, session ID,
TTY, terminal source, tmux socket, working directory, creation time, and the
evidence specific to the decision. Other archive paths log `archive` with the
channel and reason. Skipped automatic archives log the channel and the live-pane
or brief-status protection that kept the row visible. For example:

```bash
rg 'auto-archive|archive channel=' /tmp/lemonaid.log
```

These records distinguish a missing pane, an exited process, and a row kept
because its recorded tmux identity is still live or cannot be matched safely.
The watcher does not archive an older row just because another channel shares
its TTY.
