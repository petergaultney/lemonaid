# Restart one lemon

`lemonaid lemon restart <lemon>` stops a live harness and runs its configured
resume command in the same tmux pane. Install the desired harness version first;
restart does not install packages.

```sh
lemonaid lemon restart my-task.TestyJob --dry-run --json
lemonaid lemon restart my-task.TestyJob
lemonaid lemon restart --status <operation-id> --json
```

The target is a Lemon-ID, channel, or attached brief name. The command returns an
operation ID after scheduling a detached worker, so a lemon can restart itself.
Self-restart normally needs `--force`, because its tool call is part of a turn.

## What resumes

Restart uses the same resume builder as restore and `lemon resume`, including the
backend's configured `resume_command`. For a direct Codex command, the shared
builder adds `--no-daemon` so restart retains a dedicated terminal process, unless the
lemon runs on Codex's shared daemon (`--remote`): its resume keeps `--remote` in place of
`--no-daemon`, and the model and effort the live process was started with carry over. The harness restores its conversation,
model, permissions and other native settings. Lemonaid does not reconstruct or
verify those settings, parse model displays, or replay the old process's flags
and environment. Put any required launch overrides in the configured resume
command or native configuration, as for an ordinary resume.

The command adds one initial instruction:

> You were just restarted in the same native session. Keep your existing task
> and brief. Rearm any watchers or other transient state you need to manage,
> read your pending mailbox messages, and continue your existing work.

A lemon that is read when it restarts is also asked to end that turn with `(quiet)` if
nothing is waiting for you. With `'^\(quiet\)'` in [`[inbox] auto_read`](config.md#inbox),
it then stays read; an unread lemon gets no such request and stays unread.

Both supported native harnesses accept that initial prompt through the existing
resume builder. The lemon rearms its own watcher and other transient state.
Restart does not infer subscriptions, start replacement scouts, or wait for a
model's acknowledgement. The stable Lemon-ID, brief attachment, groups and parent
remain attached to the existing native session.

## Checks before stopping

A normal SessionStart hook, Codex notification or Claude statusline must have
recorded the session's OS process identity. Install session hooks with
`lemonaid hooks install` and obtain a fresh observation for older sessions.
The identity records only PID, parent, start time, executable and terminal;
there is no new native-settings database or schema migration.

Restart checks the recorded tmux socket, pane, working directory and process
ancestry. It refuses dead or ambiguous targets, unrelated terminal jobs, changed
process generations, and launchers that remain alive after their harness exits. A Codex
session that joined the shared app-server by itself cannot identify a dedicated process to
stop; use `--no-daemon`, or let lemonaid host it there with `--remote unix://` (see
[Lemons on Codex's shared daemon](codex.md#lemons-on-codexs-shared-daemon)). For a hosted
lemon, the process stopped is its terminal, never the daemon, and the new terminal counts
as resumed once it runs with the thread, since a terminal joining a running thread fires no
hook.

## Onto the shared daemon

`lemonaid lemon restart --onto-daemon <lemon>` restarts a Codex lemon that runs its own
server (`--no-daemon`) in the same pane on Codex's shared daemon, resuming the same
thread. Once the old process has stopped, lemonaid loads the thread on the daemon with the
lemon's writable roots, then types the resume with `--remote unix://`. The inbox
key `alt+d` does the same for the selected row. It refuses, before stopping anything, a
folder whose own entry in Codex's config doesn't trust it; `--interactive` goes ahead and
leaves any trust prompt for you to answer (see [folder trust](codex.md#folder-trust)).

Without `--force`, an observed busy turn or request for input refuses restart.
Draft text and arbitrary keystrokes are not inspected or preserved. Avoid typing
or starting tools during restart. `--force` permits an interrupted turn but never
overrides process or pane ownership checks.

## Fresh thread

`lemonaid lemon restart --fresh <lemon>` starts a Codex lemon on a new thread in the same
pane, for a thread Codex can no longer load. `lemon doctor` reports such a lemon with the
pane fact `thread too big to load`, and names this command. An idle Codex lemon in that state
is marked `oversized` in the inbox, and a lemon watching it is woken with the same command.
`<lemon>` is its channel (`codex:<thread>`), since a lemon with no brief has no other name.

The new process keeps the model and reasoning effort of the old one, and drops its shared-daemon
address, so the new thread runs in its own process. If the lemon has a brief, its first prompt
is that brief's task and the brief moves to the new thread's window; the old thread's history is
not carried over. A lemon with no brief starts with no prompt, so it reports success once a Codex
process runs on the pane's terminal; it has no inbox row until it gets a turn. Only Codex lemons are supported,
and `--fresh` cannot be combined with `--onto-daemon`. The same checks as a resume apply, and
`--force` is needed for a turn that is still running.

## Stop, start and failures

A short reservation drains message delivery and excludes competing resume and
handoff operations. Messages sent during cutover remain pending. The worker
rechecks the source, sends SIGTERM to that exact process and waits up to ten
seconds; it never sends SIGKILL or signals a process group.

The harness owns shutdown of its tools and helpers. Lemonaid neither classifies
helper binaries nor kills descendant jobs. Before replacing the pane, it requires
all terminal processes to have exited except the captured root shell. A surviving
job prevents replacement. Detached or previously disowned jobs are not managed.
Old registered waiters are stopped, and the resumed lemon rearms them from the
instruction above. A SIGTERM timeout leaves the original watchers untouched.

`started` means the resumed process registered on the reserved pane. The short
reservation waits up to 15 seconds for that process ownership observation, so
autoresume cannot race native startup. It does not verify model or watcher readiness. Native startup failures appear in the
pane. The saved operation includes the command and its prompt environment.
A failure before launch retains the pane for inspection. There are no automatic
replacement retries and no second supervisor. An interrupted worker becomes
`partial` after its 90-second reservation expires and its worker has exited. A live
worker keeps the channel reserved even beyond that deadline; checking status or rerunning
the worker never repeats an uncertain signal or launch. Inspect the pane and use
the saved command/environment for manual recovery. Refusals from resume or from a
dry-run on an archived lemon include the actual operation ID and a status command
that works without a live inbox row. Autoresume refuses a partial
restart until a fresh hook identifies a later live process for that session.

There is no batch mode.
