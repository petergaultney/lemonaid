# Claude Code Integration

Lemonaid's hooks put each [Claude Code](https://claude.ai/claude-code) session in the inbox, and mark it when Claude finishes responding or needs permission. With a [brief](briefs.md) attached, a Claude session can also receive [messages](messages.md) and be woken by its [watches](watch.md).

## Setup

### 1. Add hooks to Claude settings

Add to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "lemonaid claude submit"
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "lemonaid claude notify"
          }
        ]
      }
    ],
    "PermissionRequest": [
      {
        "matcher": "AskUserQuestion",
        "hooks": [
          {
            "type": "command",
            "command": "lemonaid claude notify"
          }
        ]
      }
    ],
    "Notification": [
      {
        "matcher": "permission_prompt",
        "hooks": [
          {
            "type": "command",
            "command": "lemonaid claude notify"
          }
        ]
      }
    ]
  }
}
```

This gives you:
- **UserPromptSubmit hook**: Registers the session in the inbox the moment you submit a prompt, as a read/working entry (not flagged for attention). This is what makes a session appear while it's still working, rather than only once it stops.

  The same hook names the Claude session `<emoji> <name> (<WordyBin>)`, using the session's `inbox emoji`, its name and its brief's WordyBin, so the Claude app's remote session list shows the same name lemonaid does. It returns `sessionTitle` only when that differs from the transcript's current title, and only on prompt submit: `inbox rename` and `inbox emoji` show up in Claude on the next prompt. Lemonaid always wins, so a rename made in Claude is overwritten by the next prompt. A session with neither an emoji nor a brief keeps the title Claude gave it.
- **Stop hook**: Notification when Claude finishes responding and is waiting for input
- **PermissionRequest hook**: Notification when Claude asks a question mid-turn via the `AskUserQuestion` tool (the interactive picker). Without this, questions go unnoticed if you've tabbed away - `Stop` doesn't fire because Claude hasn't finished its turn.
- **Notification hook**: Notification when Claude needs tool permission

A session enters the inbox only when a hook fires. Without the `UserPromptSubmit` hook, a session is invisible until its first `Stop` or permission prompt - so a long-running turn (especially in auto-accept mode, where permission prompts never fire) won't show up until it pauses.

### 2. Keep background waiters running

A Claude lemon waits for messages, Relay Comments, and PR events with a background Bash task
(`lemonaid mailbox watch --self`, `lemonaid watch doc`, `lemonaid watch pr`). Since Claude Code
2.1.285, a background task stops after 30 minutes by default, and a task's `timeout` can ask
for at most 2 hours unless `BASH_MAX_TIMEOUT_MS` is raised. Raise it to its cap, 2147483647 ms
(about 24.8 days), in `~/.claude/settings.json`:

```json
{
  "env": {
    "BASH_MAX_TIMEOUT_MS": "2147483647"
  }
}
```

The lemon then starts each waiter with `timeout: 2147483647`. If the harness stops a waiter
anyway, the lemon rearms it. Its stop notice says not to restart a task that already had the
maximum timeout; for a waiter, ignore that and restart it.

### 3. Let lemonaid push events into each lemon

With a brief attached, lemonaid starts a scout for each Claude lemon: `lemonaid watch
--self --push` registers it with the scout host, one process that runs every lemon's scout
and writes every batch of watch events and `tell`
messages into the session through Claude Code's inbox socket. The lemon keeps no
background task, so it gets none of the harness's check-in prompts about quiet tasks.

lemonaid's SessionStart hook and Stop check start the scout, so install them with
`lemonaid hooks install --harness claude`. `lemonaid tell` and the live inbox also start
one for a lemon that has none, and so does `lemonaid watch --self --push`.

A session in bypass-permissions mode holds a pushed message for approval instead of
reading it. Any session launched with `--allow-dangerously-skip-permissions` can reach
that mode, so for those lemons add this to `~/.claude/settings.json` (or pass it with
`--settings`):

```json
{
  "crossSessionInbound": "accept"
}
```

Other permission modes deliver pushed messages without the setting. Lemonaid reads the
setting from managed, `--settings`, project and user settings; without it, it checks the
session's launch flags and default mode for a way into bypass mode. Where a session could
hold a message, lemonaid starts no scout and the lemon runs `lemonaid watch --self` as a
background task, as before. See
[watch.md](watch.md#the-push-scout).

A pushed batch arrives as a message from another session, not as tool output, and it
can quote PR and document comments other people wrote. Claude frames it as input that
the user did not type, as it does for Codex's queued events.

### After upgrading lemonaid

When a release's notes say its hooks changed, run `lemonaid hooks install --harness claude`
so Claude Code runs the new ones. Claude Code needs no separate trust step.

## How it works

### Notification flow

1. You submit a prompt -> Claude Code runs `lemonaid claude submit`, which registers the session as read/working (it appears in the inbox immediately, without being flagged for attention)
2. Claude finishes a response (or needs permission) -> Claude Code runs `lemonaid claude notify` with session data via stdin
3. Lemonaid extracts session ID, cwd, and notification type, and flips the session to unread (needs attention)
4. The notification appears in `lma` inbox with channel `claude:<session_id_prefix>`

The working registration never reorders or re-flags an existing session: a session you're actively driving holds a stable position, and `created_at` (its birth time) is never overwritten. A prompt to an archived session brings it back as a working entry.

### Auto-dismiss via transcript watching

Lemonaid monitors Claude transcript files in `~/.claude/projects/<encoded-cwd>/<session_id>.jsonl` to detect when you provide input. For git worktrees, it also checks parent directories to find the matching Claude project path. When Claude starts working (thinking, running tools), the notification is dismissed automatically.

This is more reliable than hook-based dismiss because:
- No race conditions with the Stop hook
- Works for all input types (prompts, permission grants, etc.)
- No additional hooks needed (reduces overhead)

The transcript watcher starts automatically when the TUI runs.

### Live activity updates

While Claude is working, the notification message updates to show current activity:

- "Reading file.py" (Read tool)
- "Running pytest" (Bash tool)
- "Searching for pattern" (Grep tool)
- "Editing config.toml" (Edit tool)

## CLI commands

```bash
# Handle notification from hook (reads JSON from stdin)
lemonaid claude notify

# Dismiss current session's notification
lemonaid claude dismiss

# Binary patching for faster notifications
lemonaid claude patch-status
lemonaid claude patch
lemonaid claude patch-restore
```

## Custom statusline (optional)

Lemonaid provides an optional statusline command that shows:

- Current time with elapsed time since last message (in red)
- Working directory basename (in blue)
- Git branch (in cyan)
- Context window usage percentage (color gradient: indigo → blue → green → yellow → red → magenta)
- Model name (in the inbox's Anthropic orange) and session name (in mid-gray)
- Vim mode indicator `[N]`/`[I]`

Example output: `<14:32:15 3.2s> lemonaid feature/new-thing 23%`

It also saves each session's context window size under the state directory, so inbox rows can show context use against a share of the window; see [`[tui.context_threshold]`](config.md#tuicontext_threshold).

The session name uses 256-color gray 248 rather than the faint attribute, which some themes render almost invisible. Change it in `~/.config/lemonaid/config.toml`:

```toml
[claude.statusline]
label_color = 111  # 0-255, "default" (terminal foreground), or "dim" (faint)
```

### Setup

Add to `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "lemonaid-claude-statusline"
  },
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "lemonaid-claude-statusline write-last-message-time"
          }
        ]
      }
    ]
  }
}
```

The `UserPromptSubmit` hook records when you send a message, enabling the elapsed time display. Without this hook, elapsed time won't be shown but everything else still works.

If you also use the `lemonaid claude submit` working-registration hook (above), both commands go in the same `UserPromptSubmit` array as separate entries — they both fire on each submit.

## Faster notifications

Claude Code has a hardcoded 6-second polling interval for notification hooks, causing ~10 second delays. Lemonaid can patch the binary to reduce this to 500ms.

See [claude-patch.md](claude-patch.md) for details.

## Session naming

Claude names a conversation itself once it has some content, writing the name
into the session transcript as `type: "ai-title"` entries (field `aiTitle`).
Your `/name` (or an older `/rename`) is recorded as `customTitle` in the
transcript and as a command in `~/.claude/history.jsonl`. Lemonaid prefers,
in order:

1. `customTitle` from the transcript — your own `/name` or `/rename`
2. The latest `/name` or `/rename` for the session in `history.jsonl`
3. `aiTitle` from the transcript — Claude's generated conversation title
4. A `customTitle`, `summary` or `firstPrompt` from `sessions-index.json`, for
   older sessions
5. The tmux session name, or the working directory name

None of the first four exist when a session starts, so a new session shows a
tmux/cwd placeholder and is renamed in place once Claude assigns a title. The TUI
re-checks unnamed sessions periodically (on a background thread), so a
long-running session picks up its real name without needing another hook to fire.

A name you set yourself always wins and is never overwritten. Clearing a rename
(`r`, then empty) restores the latest title Claude has assigned, not the original
placeholder.

Note on `sessions-index.json`: current Claude versions no longer maintain this
file, so it only covers sessions from before that change. It remains the source
for `lemonaid claude bootstrap`, which imports historical sessions.

## Session files

Claude stores session data in `~/.claude/projects/<encoded_dir>/`:

```
~/.claude/projects/-Users-example-play-lemonaid/
  sessions-index.json    # Legacy session index (no longer written by current versions)
  <session_id>.jsonl     # Full conversation history, including ai-title entries
```

The transcript watcher reads these to detect activity and extract tool usage.

## Troubleshooting

### Notifications not appearing

1. **Check hooks are configured**:
   ```bash
   cat ~/.claude/settings.json | jq '.hooks'
   ```

2. **Test manually** (you can't easily test the hook, but check logs):
   ```bash
   rg 'lemonaid\\.claude' /tmp/lemonaid.log
   ```

3. **Verify Claude Code is using hooks**: Look for hook execution messages in Claude's output

### Notifications delayed by ~10 seconds

Claude Code has a 6-second polling interval. Apply the binary patch:

```bash
lemonaid claude patch
```

See [claude-patch.md](claude-patch.md) for details.

### Notifications not auto-dismissing

1. **Check watcher logs**:
   ```bash
   rg 'lemonaid\\.(watcher|claude)' /tmp/lemonaid.log
   ```

2. **Verify transcript file exists**:
   ```bash
   ls ~/.claude/projects/*/*.jsonl
   ```

3. **Check notification metadata** has `session_id` and `cwd`:
   ```bash
   lemonaid inbox list --json | jq '.[] | select(.channel | startswith("claude:"))'
   ```
