# Recovering lemons and the inbox

When many processes die at once, such as a `pkill -f` that matched too much or a machine restart, most lemons recover on their own or need only their waiters rearmed. This guide covers how to tell which, and how to repair the inbox database by hand where no command does it. After a tmux restart specifically, see [Surviving a crash](tmux.md#surviving-a-crash).

## Find the lemons that need help

```bash
lemonaid lemon doctor --all
```

It lists lemons that are `deaf` (alive, but with no mailbox waiter, so a `tell` to them won't be read), `parked` (Claude Code moved the conversation to a background job) or `dead` (the harness exited). Its facts and their limits are in [for-lemons](for-lemons.md#checking-on-lemons-lemon-doctor). `lemonaid tell` also exits 1 when the recipient won't read the message, and logs it to `dead-letters.jsonl` in the mailbox root.

`doctor` does not compare a brief's `## Watching` with the waiters actually running, or look for a frozen terminal. For a lemon it calls healthy but that has gone quiet:

1. **Waiters:** for each `lemonaid watch ... --wait X` line in `## Watching`, look for it in `ps -axww`. Paths can contain spaces, so match the whole string and not its first word.
2. **Frozen input:** `tmux capture-pane -p -t <pane>` shows text sitting after the prompt with no activity. A healthy idle lemon has an empty prompt. Find the pane in the lemon's inbox metadata (`tmux_pane_identity`); a brief's recorded tmux window goes stale when windows are renumbered.
3. **Unsaved work:** `git status` and `git log @{u}..` in its directory, before resuming it.

Don't trust `pane_current_command`. Claude Code titles itself with its version, and a shell wrapper such as `fish -c ...; exec fish` shows the shell over a live harness. A killed harness leaves a shell prompt whose last status is 143 (SIGTERM) and, for Claude, a `claude --resume <id>` line in the scrollback.

## Bring them back

- **A lemon with missing waiters:** `lemonaid tell <lemon> "rearm the waiters in your brief"`. A Claude lemon reads it only if its mailbox waiter is armed; otherwise resume it.
- **A dead lemon:** `lemonaid lemon resume <lemon>`.
- **A lemon whose place was tossed:** `lemonaid lemon resume <lemon> --recreate` revives its brief and recreates its directory and tmux session first.
- **A lemon stopped by a failed move:** `lemonaid lemon resume <lemon>` starts it in the destination; `lemonaid lemon move --status <operation-id>` says whether it was stopped.
- **A dead Claude, by hand:** `claude --resume <id> "<prompt>"` with a prompt telling it to rearm its waiters. A session that ended in the middle of a tool call can refuse to resume without one.
- **A dead Codex, by hand:** `codex --no-daemon resume <id>`.
- **A dead lemon with uncommitted or unpushed work:** decide yourself whether to resume it; a script shouldn't.
- **A parked Claude lemon:** see [below](#a-parked-claude-lemon).
- **A Codex lemon whose messages Codex holds:** see [below](#a-codex-lemon-whose-messages-codex-holds).

Stop a waiter with `lemonaid watch stop --self`. Never kill waiters by pattern: `pkill -f watch` stops every lemon's matching waiters, not only yours.

## A parked Claude lemon

A Left Arrow on an empty Claude Code prompt opens the agents view, and Claude Code moves the conversation to a background job. The job is a fork with a new session ID, and the job's ID is the first 8 characters of that session ID. `lemonaid tell` names the job, and `lemonaid lemon doctor` shows the lemon as `parked`.

To bring the conversation back, press Esc or Enter in the agents view in the lemon's pane. If the agents view is closed, run `claude --resume <the job's session ID>` in the pane, which runs `claude attach <job>`. Each way, the pane shows the job, but the conversation keeps running in the job's own process, under the job's session ID and on a terminal of its own. lemonaid still has the brief on the old session's channel, and doesn't move it yet. To move it by hand:

1. Send the conversation a prompt, so that the job's hooks give its session an inbox row.
2. Run `lemonaid brief attach --channel claude:<job> --force <brief>`. Without `--force` it refuses, since the old session still holds the brief.

The next `tell`, or the lemon's next Stop check, then starts a scout on the job's socket, which delivers the messages and events that waited.

## A Codex lemon whose messages Codex holds

`lemonaid tell` says why the lemon won't read, and `lemonaid lemon doctor` shows it as `parked`. Look at the lemon's pane:

- **After an Esc interrupt,** the pane shows the lemon at its prompt. Any prompt there starts a turn. When that turn ends, Codex runs the messages it holds, oldest first.
- **If the pane shows another thread,** `/resume` the lemon's thread there.

lemonaid types nothing into the pane for you. See [codex](codex.md#messages-codex-holds).

## A lemon whose harness starts no turn for a message

`lemonaid tell` and `lemonaid lemon doctor` show the lemon as `parked`, with the time of a message its harness accepted and started no turn for. The mark clears once a turn starts or ends. Its conversation shows the message unanswered.

- **An OpenClaw lemon:** OpenClaw logs why a turn didn't start only at its verbose level, so start with the gateway's diagnostics, such as `openclaw gateway call diagnostics.stability` right after sending the lemon a message. One known cause is a full session that OpenClaw won't compact, such as one created by `sessions_spawn`. To move such a lemon, fork its session from just before the unanswered message (`openclaw gateway call sessions.fork`); a fork is a root session. Send the fork a message asking it to run `lemonaid openclaw register --session-key <the fork's key>`, then run `lemonaid brief attach --channel openclaw:<the fork's key> --force <brief>` and send the unanswered message again.

## Back the database up

Copy the database through SQLite, not with `cp`:

```sh
sqlite3 ~/.local/share/lemonaid/lemonaid.db ".backup '$HOME/lemonaid.db.bak-2026-12-16'"
```

With [write-ahead logging](#when-lemonaid-waits-on-its-database) on, recent changes sit in a second file, `lemonaid.db-wal`, so a plain copy of `lemonaid.db` alone can be missing them. A backup that takes a snapshot of the whole disk gets both files.

To put a backup back, which loses everything saved since it was made:

1. Stop what uses the database: inboxes, grove windows, watchers, and the agents whose hooks write to it. One still running can save over the restored data, or go on showing the old.
2. Restore through SQLite too, so that a leftover `-wal` file isn't applied to the backup:

   ```sh
   sqlite3 ~/.local/share/lemonaid/lemonaid.db ".restore '$HOME/lemonaid.db.bak-2026-12-16'"
   ```

3. Start them again once it succeeds.

## When lemonaid waits on its database

With many lemons, keys and commands can stall for seconds, mostly just after lemonaid restarts, and log `database is locked`. SQLite's default is that a process saving a change waits until nobody is reading, and nobody can start reading while it waits. With write-ahead logging, reading and saving don't wait for each other; two processes that save at once still take turns.

```sh
lemonaid inbox write-ahead      # say whether it is on
lemonaid inbox write-ahead on
lemonaid inbox write-ahead off
```

It is off until you switch it on, and the setting stays with the database file. Running lemonaid processes pick it up without a restart.

- **SQLite versions before 3.51.3,** other than 3.50.7 and 3.44.6, have [a bug](https://sqlite.org/wal.html#walresetbug) that can, rarely, corrupt a write-ahead database. Every program that writes to the database needs a fixed version, and `on` can check only its own: it refuses under an affected one. A lemonaid process using one on a write-ahead database logs a warning, but versions of lemonaid from before this command don't. `python -c 'import sqlite3; print(sqlite3.sqlite_version)'` says which a Python has.
- **Keep the database on a local disk.** Write-ahead logging doesn't work over a network filesystem.
- **A sandboxed process needs to write in the database's folder** to open it when no other process has it open, even only to read.
- **`off` needs every other process using the database stopped,** and says so if one isn't.

## Repair the database by hand

Use a command where one exists. For a brief attached to the wrong lemon, see [A brief attached to the wrong thread](hq.md#a-brief-attached-to-the-wrong-thread); for a Codex session with no tty, see [Codex through the shared daemon](hq.md#codex-through-the-shared-daemon). For the rest, the database is `~/.local/share/lemonaid/lemonaid.db` (`LEMONAID_DB` replaces it). [Back it up](#back-the-database-up) first, and open it with `sqlite3 -cmd ".timeout 5000"` so a busy `lma` doesn't make the write fail.

- **An archived lemon is missing from the inbox but still running.** Archiving hides a row even when its lemon is alive and pinned. Pressing `Z` in the same `lma` session undoes it; later, set the lemon's newest row back:

  ```sql
  update notifications set status = 'read'
  where id = (select max(id) from notifications where channel = '<channel>')
    and status = 'archived';
  ```

- **A deleted group.** Membership lives in `lemon_group_members` (`group_id`, `lemon_id`), and each member brief's `Groups:` line carries it too. Recreate it with `lemonaid group create <name>` and `lemonaid group add <name> <lemon-id> --also`, which restores a membership without taking the lemon out of the groups it has now. A backup of the database lists who was in it. Leave out archived lemons, or the group comes back full of dead rows.
- **A pin.** `pins` holds one row per channel with its position, and survives archiving. A lemon resumed on a new channel needs a new pin.
- **Two lemons with the same ID.** `lemonaid brief id --channel <channel> --reroll` picks a new name for one and keeps the old one as an alias.
